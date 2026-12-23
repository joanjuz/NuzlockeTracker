"""Resumen y comparación de aventuras: datos, API local e imagen guardada."""
import base64
import json
import sys
import tempfile
import threading
import types
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import MagicMock, patch

from tracker.api import make_handler
from tracker.desktop_export import DesktopExportApi
from tracker.progress import RunProgress
from tracker.run_profiles import RunProfileStore
from tracker.service import TrackerService
from tracker.summary import run_summary, stored_summaries

PNG = b'\x89PNG\r\n\x1a\n' + b'datos'


def mon(number, **extra):
    return {'species_id': 25, 'species': 'Pikachu', 'nickname': f'Pika{number}', 'origin_version': 33, 'encryption_constant': 770000 + number,
            'met_location_id': number, 'met_location': f'Ruta {number}', 'checksum_valid': True, 'hp': 20, 'max_hp': 20, 'level': 5, **extra}


class SummaryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / 'runtime'
        self.root.mkdir()

    def history(self, directory, suffix='', deaths=1):
        progress = RunProgress(directory / f'state{suffix}-progress.json')
        progress.remember([mon(1)] + [None] * 5, {})
        progress.remember([mon(1), mon(2), mon(3)] + [None] * 3, {})
        for number in range(1, deaths + 1):
            progress.mark_dead(mon(number))
        progress.persist()
        return progress

    def test_figures_dates_and_no_private_keys(self):
        progress = self.history(self.root)
        progress.set_level_caps([{'name': 'Primero', 'cap': 10}], None)
        progress.set_current_stage(progress.data['level_caps']['stages'][0]['id'])
        summary = run_summary(progress.data, [mon(2), None], 'Ultra Moon 1.0')
        self.assertEqual((summary['captures'], summary['routes'], summary['missed'], len(summary['deaths'])), (3, 3, 0, 1))
        self.assertTrue(summary['start']['exact'])
        self.assertEqual(summary['stage'], {'name': 'Primero', 'cap': 10})
        self.assertEqual([m['nickname'] for m in summary['team']], ['Pika2'])
        self.assertGreaterEqual(summary['last_at'], summary['start']['at'])
        self.assertNotIn('77000', json.dumps(summary))

    def test_older_history_without_dates(self):
        progress = self.history(self.root, deaths=0)
        del progress.data['timeline']
        summary = run_summary(progress.data, [], 'Ultra Moon 1.0')
        self.assertEqual((summary['start'], summary['last_at']), ({'at': None, 'exact': False}, None))
        progress.mark_dead(mon(1))
        summary = run_summary(progress.data, [], 'Ultra Moon 1.0')
        self.assertEqual(summary['start'], {'at': summary['deaths'][0]['at'], 'exact': False})
        self.assertEqual(run_summary(None, None, 'x')['captures'], 0)

    def test_saved_runs_are_only_read(self):
        self.history(self.root)
        self.history(self.root, '-ultra-sun', deaths=2)
        (self.root / 'state.json').write_text(json.dumps({'game': 'Ultra Sun 1.0', 'party': [mon(3)]}), encoding='utf-8')
        (self.root / 'state-pok-mon-x-1-0-progress.json').write_text('{roto', encoding='utf-8')
        before = {p.name: p.read_bytes() for p in self.root.iterdir()}
        found = {s['game']: s for s in stored_summaries(self.root, TrackerService.progress_suffix)}
        self.assertEqual({g: (len(s['deaths']), len(s['team'])) for g, s in found.items()}, {'Ultra Sun 1.0': (2, 1), 'Ultra Moon 1.0': (1, 0)})
        self.assertEqual(stored_summaries(self.root, TrackerService.progress_suffix, skip='Ultra Sun 1.0'), [found['Ultra Moon 1.0']])
        self.assertEqual({p.name: p.read_bytes() for p in self.root.iterdir()}, before)

    def get(self, **options):
        service = TrackerService(self.root / 'state.json')
        server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(service, 'secreto', **options))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/api/summary', timeout=10) as response:
            return json.load(response)['runs']

    def test_api_lists_the_open_run_first(self):
        store = RunProfileStore(self.root)
        other = store.create('Otra aventura')
        self.history(self.root)
        self.history(store.directory(other['id']), deaths=2)
        runs = self.get(profiles=types.SimpleNamespace(profiles=store))
        self.assertEqual([(r['name'], len(r['deaths'])) for r in runs], [('Partida principal', 1), ('Otra aventura', 2)])
        self.assertEqual(len({r['id'] for r in runs}), 2)
        self.assertEqual([r['name'] for r in self.get()], ['Partida abierta'])

    def test_native_image_export(self):
        window, webview = MagicMock(), types.ModuleType('webview')
        webview.FileDialog = types.SimpleNamespace(SAVE=1)
        target = self.root / 'mi resumen'
        window.create_file_dialog.return_value = (str(target),)
        api = DesktopExportApi(MagicMock(), window)
        with patch.dict(sys.modules, webview=webview):
            self.assertEqual(api.save_export('summary', base64.b64encode(PNG).decode()), {'saved': True, 'name': 'mi resumen.png'})
            self.assertEqual((self.root / 'mi resumen.png').read_bytes(), PNG)
            self.assertEqual(window.create_file_dialog.call_args.kwargs['save_filename'], 'resumen-aventura.png')
            window.create_file_dialog.reset_mock()
            for wrong in (None, 5, 'no es base64!', base64.b64encode(b'<html>').decode()):
                self.assertEqual(api.save_export('summary', wrong), {'error': 'La imagen no es válida'})
            window.create_file_dialog.assert_not_called()


if __name__ == '__main__':
    unittest.main()
