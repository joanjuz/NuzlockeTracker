"""Avisos personalizables de OBS: ajustes, imagen y sonido propios, prueba y exportación."""
import base64
import io
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from tracker.overlay import DEFAULT, OverlayManager
from tracker.overlay.settings import ALERT_KINDS, CHOICES, validated_settings
from tracker.service import TrackerService

WAV = b'RIFF\x24\x00\x00\x00WAVEfmt '
OGG = b'OggS' + b'\0' * 20
MP3 = b'ID3' + b'\0' * 20


def b64(raw):
    return base64.b64encode(raw).decode()


def picture(fmt='PNG', frames=1):
    out = io.BytesIO()
    images = [Image.new('RGBA', (8, 8), color) for color in ('red', 'blue')][:frames]
    images[0].save(out, format=fmt, **({'save_all': True, 'append_images': images[1:]} if frames > 1 else {}))
    return out.getvalue()


class AlertSettingsTests(unittest.TestCase):
    def test_saved_settings_from_the_previous_version_look_the_same(self):
        old = {k: v for k, v in DEFAULT.items() if not k.startswith('alert_') and k not in
               ('alerts_text_color', 'alerts_font_file', 'alerts_outline', 'alerts_outline_color')}
        clean = validated_settings({**old, 'name_color': '#123456'})
        self.assertEqual(clean['alerts_text_color'], '#123456')
        self.assertEqual({k: v for k, v in clean.items() if k.startswith('alert_')},
                         {k: v for k, v in DEFAULT.items() if k.startswith('alert_')})
        self.assertEqual([DEFAULT[f'alert_{k}_title'] for k in ALERT_KINDS], ['¡Nueva captura!', 'Ha caído', 'Nueva etapa'])

    def test_every_setting_and_choice_has_its_control(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / 'web' / 'overlay-editor.html').read_text(encoding='utf-8')
        for key in (k for k in DEFAULT if k.startswith('alert')):
            with self.subTest(key=key):
                self.assertEqual(html.count(f'id="{key}"'), 1)
                if key in CHOICES:
                    offered = re.findall(r'value="([a-z]+)"', html.split(f'id="{key}"')[1].split('</select>')[0])
                    self.assertLessEqual(set(offered), set(CHOICES[key][0]))
                    self.assertIn(DEFAULT[key], offered)

    def test_strict_values(self):
        validated_settings({'alert_death_title': 'Adiós, {mote}', 'alert_death_line1': ''})
        for key, value in (('title', 'a' * 81), ('title', 'dos\nlíneas'), ('line1', 5), ('style', 'video'), ('effect', 'x'),
                           ('speed', 99), ('seconds', 16), ('volume', 101), ('color', 'red'), ('sound', 1), ('gray', None)):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validated_settings({'alert_death_' + key: value})


class AlertMediaTests(unittest.TestCase):
    def manager(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        return OverlayManager(TrackerService(root / 'state.json'), root, root / 'layout')

    def setUp(self):
        self.overlay = self.manager()

    def test_import_replace_and_remove(self):
        self.assertEqual(set(self.overlay.public_settings()['alert_media_versions'].values()), {''})
        for raw, mime in ((picture(), 'image/png'), (picture('GIF', 2), 'image/gif'), (picture('PNG', 2), 'image/png')):
            versions = self.overlay.set_alert_media('death', 'image', b64(raw))['versions']
            self.assertTrue(versions['death_image'])
            self.assertEqual(self.overlay.alert_file('death', 'image')[1], mime)
            self.assertEqual(len(list(self.overlay.alert_media.iterdir())), 1, 'solo queda el último')
        for raw, mime in ((WAV, 'audio/wav'), (OGG, 'audio/ogg'), (MP3, 'audio/mpeg')):
            self.overlay.set_alert_media('stage', 'sound', b64(raw))
            self.assertEqual(self.overlay.alert_file('stage', 'sound'), (raw, mime))
        self.assertIsNone(self.overlay.alert_file('capture', 'sound'))
        self.overlay.set_alert_media('death', 'image', None)
        self.assertIsNone(self.overlay.alert_file('death', 'image'))

    def test_rejected_files_change_nothing(self):
        self.overlay.set_alert_media('death', 'sound', b64(WAV))
        cases = [('death', 'sound', b64(b'<html>')), ('death', 'sound', 'no base64!'), ('death', 'sound', 5),
                 ('death', 'sound', b64(b'ID3' + b'\0' * 4_000_001)), ('death', 'image', b64(b'<svg/>')), ('death', 'image', b64(WAV)),
                 ('../x', 'sound', b64(WAV)), ('death', 'video', b64(WAV)), ('nada', 'image', None)]
        for kind, part, data in cases:
            with self.subTest(kind=kind, part=part), self.assertRaises(ValueError):
                self.overlay.set_alert_media(kind, part, data)
        self.assertEqual([p.name for p in self.overlay.alert_media.iterdir()], ['death-sound.wav'])

    def test_export_and_import_carry_them(self):
        self.overlay.set_alert_media('death', 'sound', b64(OGG))
        self.overlay.set_alert_media('capture', 'image', b64(picture()))
        self.overlay.set_settings({**DEFAULT, 'alert_death_title': 'Muerto', 'alert_death_sound': True})
        bundle = self.overlay.export_bundle()
        other = self.manager()
        with self.assertRaises(ValueError):
            other.import_bundle({**bundle, 'alert_media': {**bundle['alert_media'], 'death_sound': b64(b'malo')}})
        with self.assertRaises(ValueError):
            other.import_bundle({**bundle, 'alert_media': {'../../x_sound': b64(OGG)}})
        self.assertFalse(other.alert_media.exists(), 'un archivo malo no deja nada a medias')
        other.import_bundle(bundle)
        self.assertEqual(other.alert_file('death', 'sound'), (OGG, 'audio/ogg'))
        self.assertEqual(other.alert_file('capture', 'image')[1], 'image/png')
        self.assertEqual(other.get_settings()['alert_death_title'], 'Muerto')
        other.import_bundle({k: v for k, v in bundle.items() if k != 'alert_media'})  # Exported by an older version.
        self.assertIsNotNone(other.alert_file('death', 'sound'))

    def test_test_alert_is_brief_and_saves_nothing(self):
        before = self.overlay.service.snapshot()['progress']
        self.overlay.test_alert('death')
        found = self.overlay.public_state()['events']
        self.assertEqual([(e['kind'], e['test']) for e in found], [('death', True)])
        self.assertEqual(self.overlay.public_state()['events'], found, 'el mismo identificador en todas las fuentes')
        self.assertEqual(self.overlay.service.snapshot()['progress'], before)
        with patch('tracker.overlay.alerts.time.monotonic', return_value=self.overlay._alert_test[0] + 6):
            self.assertEqual(self.overlay.public_state()['events'], [])
        with self.assertRaises(ValueError):
            self.overlay.test_alert('otro')


if __name__ == '__main__':
    unittest.main()
