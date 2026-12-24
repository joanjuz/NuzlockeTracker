"""Dated copies: what they hold, how long they stay and how they come back."""
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import tracker.backups as backups
from tracker.desktop_backend import LocalBackend
from tracker.backups import BackupStore, read_run, write_run
from tracker.layout_export import BLANK_PNG, PartyLayoutExporter
from tracker.progress import RunProgress


def history(*missed):
    return json.dumps({**RunProgress.empty_data(), 'missed_routes': list(missed)}).encode()


class StoreTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.run_dir = Path(folder.name) / 'run'
        self.run_dir.mkdir()
        self.store = BackupStore(Path(folder.name) / 'copias')
        self.save('state-progress.json', history('1'))

    def save(self, name, raw):
        (self.run_dir / name).write_bytes(raw)

    def create(self, kind='auto'):
        return self.store.create('run-1', 'Mi partida', self.run_dir, kind)

    def test_credentials_and_unknown_files_are_never_copied(self):
        private = ('companion-credentials.json', 'companion-soul.json', 'companion-cache.json',
                   'companion-multiplayer.json', 'soul-connection.bin', 'nuevo.json', 'state-progress.json.bak')
        for name in private:
            self.save(name, b'{"token": "SECRETO"}')
        self.save('state-volt-white-2-progress.json', history())
        path = self.store.root / 'run-1' / (self.create() + '.zip')
        with zipfile.ZipFile(path) as archive:
            self.assertEqual(set(archive.namelist()),
                             {'copia.json', 'state-progress.json', 'state-volt-white-2-progress.json'})
            self.assertFalse(any(b'SECRETO' in archive.read(name) for name in archive.namelist()))

    def test_automatic_copies_only_when_the_adventure_changes(self):
        self.assertIsNotNone(self.create())
        self.save('state.json', b'{"revision": 9}')
        self.assertIsNone(self.create())
        self.assertIsNotNone(self.create('manual'))
        self.save('state-progress.json', history('1', '2'))
        self.assertIsNotNone(self.create())
        self.assertEqual(len(self.store.copies('run-1')), 3)

    def test_copies_of_the_same_second_keep_their_order(self):
        with patch.object(backups, 'datetime') as clock:
            from datetime import datetime
            clock.now.return_value = datetime(2026, 1, 1, 8)
            made = [self.create(kind) for kind in ('manual', 'eliminar', 'manual')]
        self.assertEqual([copy['id'] for copy in self.store.copies('run-1')], made[::-1])

    def test_an_empty_run_is_not_copied(self):
        (self.run_dir / 'state-progress.json').unlink()
        self.save('state.json', b'{}')
        self.assertIsNone(self.create('manual'))
        self.assertFalse(self.store.root.exists())

    def test_old_automatic_copies_go_and_manual_ones_stay(self):
        clock = patch.object(backups, 'datetime')
        now = clock.start()
        self.addCleanup(clock.stop)
        from datetime import datetime, timedelta
        start = datetime(2026, 1, 1, 8)
        now.now.return_value = start
        manual = self.create('manual')
        for hour in range(2 * 40):
            now.now.return_value = start + timedelta(hours=12 * hour, minutes=1)
            self.save('state-progress.json', history(str(hour)))
            self.create()
        copies = [copy['id'] for copy in self.store.copies('run-1')]
        self.assertIn(manual, copies)
        automatic = [copy for copy in copies if copy != manual]
        self.assertEqual(len({copy[:8] for copy in automatic}), 30)
        self.assertEqual(automatic[0], '20260209-200100-auto')
        self.assertLessEqual(len(automatic), 40)

    def test_damaged_or_foreign_copies_are_refused(self):
        name = self.create()
        path = self.store.root / 'run-1' / (name + '.zip')
        good = path.read_bytes()
        with zipfile.ZipFile(path, 'a') as archive:
            archive.writestr('../fuera.json', '{}')
        with self.assertRaisesRegex(ValueError, 'dañada'):
            self.store.load('run-1', name)
        for raw in (good[:80], b''):
            path.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, 'dañada'):
                self.store.load('run-1', name)
            self.assertEqual(self.store.copies('run-1'), [])
        for ident, copy in (('../run', name), ('run-1', '../' + name), ('run-1', None), ('run-1', 5)):
            with self.assertRaises(ValueError):
                self.store.load(ident, copy)

    def test_a_history_that_does_not_validate_is_refused(self):
        self.save('state-progress.json', b'{"deaths": 3}')
        with self.assertRaisesRegex(ValueError, 'dañada'):
            self.store.load('run-1', self.create())

    def test_a_failed_restore_puts_everything_back(self):
        self.save('obs-overlay.json', b'{"gap": 1}')
        before = read_run(self.run_dir)
        real, calls = backups.os.replace, []

        def fail_second(source, target):
            calls.append(target)
            if len(calls) == 2:
                raise OSError('disco lleno')
            real(source, target)
        with patch.object(backups.os, 'replace', fail_second), self.assertRaises(OSError):
            write_run(self.run_dir, {'state-progress.json': history('9'), 'obs-presets.json': b'{}'})
        self.assertEqual(read_run(self.run_dir), before)
        self.assertEqual(list(self.run_dir.glob('.*')), [])


class LiveBackupTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for mock in (patch('tracker.desktop_backend.PartyLayoutExporter', side_effect=lambda *args, **kwargs:
                           PartyLayoutExporter(*args, downloader=lambda _: BLANK_PNG, **kwargs)),
                     patch('tracker.desktop_backend.CompanionSync.start')):
            mock.start()
            self.addCleanup(mock.stop)
        self.backend = LocalBackend(self.root / 'runtime', 'principal').start()
        self.addCleanup(lambda: self.backend.close())

    def call(self, path, payload=None, token=None):
        request = Request(self.backend.url + path, data=None if payload is None else json.dumps(payload).encode(),
                          headers={'Content-Type': 'application/json', 'X-Tracker-Token': token or self.backend.token})
        with urlopen(request, timeout=30) as response:
            return json.load(response)

    def test_restoring_goes_back_and_can_be_undone(self):
        self.backend.service.progress.set_miss('10', True)
        self.assertTrue(self.call('api/backups', {'action': 'create'})['created'])
        first = self.call('api/backups')['copies'][0]['id']
        self.backend.service.progress.set_miss('20', True)
        credentials = self.backend.runtime / 'companion-credentials.json'
        credentials.write_text('{"token": "x"}', encoding='utf-8')
        result = self.call('api/backups', {'action': 'restore', 'run': 'principal', 'copy': first})
        self.assertEqual(self.backend.service.progress.data['missed_routes'], ['10'])
        self.assertEqual(credentials.read_text(encoding='utf-8'), '{"token": "x"}')
        undo = next(copy for copy in result['copies'] if copy['kind'] == 'restaurar')
        self.call('api/backups', {'action': 'restore', 'run': 'principal', 'copy': undo['id']})
        self.assertEqual(self.backend.service.progress.data['missed_routes'], ['10', '20'])
        self.assertTrue(self.backend.worker.is_alive())

    def test_a_bad_copy_leaves_the_open_run_running(self):
        service = self.backend.service
        with self.assertRaises(HTTPError) as error:
            self.call('api/backups', {'action': 'restore', 'run': 'principal', 'copy': '20260101-000000-auto'})
        self.assertEqual(error.exception.code, 400)
        error.exception.close()
        self.assertIs(self.backend.service, service)
        self.assertFalse(service.stop.is_set())

    def test_the_token_is_required(self):
        with self.assertRaises(HTTPError) as error:
            self.call('api/backups', {'action': 'create'}, token='otro')
        self.assertEqual(error.exception.code, 403)
        error.exception.close()

    def test_a_deleted_run_can_be_recovered(self):
        created = self.backend.create_profile('Aventura')['created']
        self.backend.switch_profile(created)
        self.backend.service.progress.set_miss('30', True)
        self.backend.switch_profile('principal')
        with self.assertRaisesRegex(ValueError, 'Abre esa partida'):
            self.backend.backups.create(created, 'Aventura', self.backend.profiles.directory(created), 'manual')
            self.backend.restore_backup(created, self.backend.backups.copies(created)[0]['id'])
        self.backend.delete_profile(created)
        deleted = self.call('api/backups')['deleted']
        self.assertEqual([(run['id'], run['name']) for run in deleted], [(created, 'Aventura')])
        self.assertEqual(deleted[0]['copies'][0]['kind'], 'eliminar')
        result = self.call('api/backups', {'action': 'restore', 'run': created, 'copy': deleted[0]['copies'][0]['id']})
        self.assertEqual((result['deleted'], self.backend.profile), ([], 'principal'))
        self.backend.switch_profile(created)
        self.assertEqual(self.backend.service.progress.data['missed_routes'], ['30'])

    def test_opening_a_run_copies_it_and_a_full_disk_does_not_stop_it(self):
        created = self.backend.create_profile('Otra')['created']
        self.backend.service.progress.set_miss('10', True)
        self.backend.switch_profile(created)
        self.backend.switch_profile('principal')
        self.assertEqual([copy['kind'] for copy in self.call('api/backups')['copies']], ['auto'])
        with patch.object(BackupStore, 'create', side_effect=OSError('lleno')):
            self.backend.switch_profile(created)
            self.backend.switch_profile('principal')
            self.assertIn('espacio libre', self.backend.backups_status()['error'])

    def test_deleting_the_main_run_leaves_no_credentials(self):
        names = ('soul-connection.bin', 'companion-soul.json', 'definitive-game-data.json', 'obs-presets.json')
        created = self.backend.create_profile('Otra')['created']
        self.backend.switch_profile(created)
        for name in names:
            (self.root / 'runtime' / name).write_bytes(b'{}')
        self.backend.delete_profile('principal')
        self.assertEqual([name for name in names if (self.root / 'runtime' / name).exists()], [])


if __name__ == '__main__':
    unittest.main()
