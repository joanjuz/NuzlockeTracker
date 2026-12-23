"""Fechas de la aventura y avisos de OBS."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tracker.overlay import OverlayManager
from tracker.overlay.alerts import recent_events
from tracker.progress import RunProgress
from tracker.service import TrackerService
from tracker.timeline import events, validated_timeline


def mon(number, **extra):
    return {'species_id': 25, 'species': 'Pikachu', 'nickname': f'Pika{number}', 'origin_version': 33, 'encryption_constant': number,
            'met_location_id': 8, 'met_location': 'Ruta 1', 'checksum_valid': True, 'hp': 20, 'max_hp': 20, 'level': 5, **extra}


def party(*numbers):
    return ([mon(n) for n in numbers] + [None] * 6)[:6]


def box(*numbers):
    return ([mon(n) for n in numbers] + [None] * 30)[:30]


class TimelineTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'state-progress.json'
        self.progress = RunProgress(self.path)

    def dated(self):
        return sorted(self.progress.data['timeline']['captures'])

    def test_a_new_run_is_dated_from_the_starter(self):
        self.assertFalse(self.progress.remember(party(), {}))
        self.assertNotIn('timeline', self.progress.data)
        self.progress.remember(party(1), {})
        self.progress.remember(party(1, 2), {})
        block = self.progress.data['timeline']
        self.assertEqual(block['started_at'], block['captures']['33:1'])
        self.assertEqual(self.dated(), ['33:1', '33:2'])

    def test_a_run_under_way_does_not_invent_dates(self):
        self.progress.remember(party(1, 2, 3), {})
        self.assertIsNone(self.progress.data['timeline']['started_at'])
        self.assertEqual(self.dated(), [])
        self.progress.remember(party(1, 2, 3), {'1': box(10, 11)})
        self.assertEqual(self.dated(), [], 'una caja vista por primera vez no son capturas')
        self.progress.remember(party(1, 2, 3), {'1': box(10, 11, 12)})
        self.assertEqual(self.dated(), ['33:12'])
        self.progress.remember(party(1, 2, 3, 10), {'1': box(11, 12)})
        self.assertEqual(self.dated(), ['33:12'], 'sacar uno del PC no es capturarlo')

    def test_history_from_an_older_version(self):
        old = RunProgress(self.path)
        old.remember(party(1, 2), {})
        del old.data['timeline']
        old.persist()
        self.progress = RunProgress(self.path)
        self.progress.remember(party(1, 2), {'1': box()})
        self.assertEqual((self.dated(), self.progress.data['timeline']['started_at']), ([], None))
        self.progress.remember(party(1, 2, 3), {'1': box()})
        self.assertEqual(self.dated(), ['33:3'])

    def test_saved_restored_and_never_a_reason_to_lose_the_history(self):
        self.progress.remember(party(1), {})
        self.progress.remember(party(1, 2), {})
        self.assertEqual(RunProgress(self.path).data['timeline'], self.progress.data['timeline'])
        for damaged in (5, {}, {'version': 1, 'since': 'ayer', 'captures': {}, 'known_boxes': [], 'stages': []}):
            data = json.loads(self.path.read_text(encoding='utf-8'))
            data['timeline'] = damaged
            self.path.write_text(json.dumps(data), encoding='utf-8')
            loaded = RunProgress(self.path)
            self.assertIsNone(loaded.recovered_from)
            self.assertNotIn('timeline', loaded.data)
            self.assertEqual(len(loaded.data['encounters']), 2)
        newer = {'version': 9, 'algo': 1}
        self.assertIs(validated_timeline(newer), newer)
        self.progress.data['timeline'] = newer
        self.progress.remember(party(1, 2, 3), {})
        self.assertEqual(self.progress.data['timeline'], newer)

    def test_stage_changes(self):
        self.progress.set_level_caps([{'name': 'Primero', 'cap': 10}, {'name': 'Segundo', 'cap': 20}])
        ids = [s['id'] for s in self.progress.data['level_caps']['stages']]
        self.assertNotIn('timeline', self.progress.data)
        for stage in (ids[0], ids[0], ids[1], None):
            self.progress.set_current_stage(stage)
        self.assertEqual([(s['name'], s['cap']) for s in self.progress.data['timeline']['stages']], [('Primero', 10), ('Segundo', 20)])

    def test_events_are_ordered(self):
        self.progress.remember(party(1), {})
        self.progress.remember(party(1, 2), {})
        self.progress.mark_dead(mon(1))
        self.assertEqual([(e['kind'], e['key']) for e in events(self.progress.data)],
                         [('capture', '33:1'), ('capture', '33:2'), ('death', '33:1')])
        self.assertEqual(len(events(self.progress.data, 1)), 1)
        self.assertEqual(events(None), [])


class AlertTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.service = TrackerService(root / 'state.json')
        self.overlay = OverlayManager(self.service, root, root / 'layout')

    def read(self, members):
        self.service.update(party=members, stale=False, connection={'status': 'connected', 'message': ''})

    def test_captures_and_deaths_without_private_data(self):
        self.read(party(1111111, 2222222))
        self.assertEqual(self.overlay.public_state()['events'], [], 'conectar no avisa de lo que ya había')
        self.read(party(1111111, 2222222, 3333333))
        self.read([mon(1111111, hp=0), *party(2222222, 3333333)[:5]])
        found = self.overlay.public_state()['events']
        self.assertEqual([(e['kind'], e['nickname'], e['route']) for e in found],
                         [('capture', 'Pika3333333', 'Ruta 1'), ('death', 'Pika1111111', 'Ruta 1')])
        self.assertEqual(len({e['id'] for e in found}), 2)
        text = json.dumps(found)
        for private in ('1111111"', '33:', 'encryption', 'origin'):
            self.assertNotIn(private, text.replace('Pika1111111', '').replace('Pika3333333', ''))
        self.assertEqual(self.overlay.graveyard_entry_for(found[0]['image_rev'])['nickname'], 'Pika3333333')
        self.assertIsNone(self.overlay.graveyard_entry_for('0' * 12))

    def test_only_recent_events(self):
        self.read(party(1))
        progress = self.service.snapshot()['progress']
        now = datetime.now(timezone.utc)
        self.assertEqual(len(recent_events(progress, now)), 1)
        self.assertEqual(recent_events(progress, now + timedelta(seconds=60)), [])
        self.assertEqual(recent_events(progress, now - timedelta(hours=2)), [], 'reloj atrasado')


if __name__ == '__main__':
    unittest.main()
