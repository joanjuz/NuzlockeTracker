"""Actualizar desde la aplicación: descarga, comprobación y cambio del EXE, sin red."""
import hashlib
import io
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from tracker.desktop_backend import LocalBackend
from tracker.desktop_home import acquire_profile_lock
from tracker import update_install
from tracker.update_install import UpdateInstaller, clean_environment, expected_hash, trusted

NEW = b'MZ' + b'nuevo' * 300_000


class Response(io.BytesIO):
    def __init__(self, raw, length=None):
        super().__init__(raw)
        self.headers = {'Content-Length': str(len(raw) if length is None else length)}


def sums(raw):
    return ('\ufeff' + '0' * 64 + '  PokemonTracker-Windows-x64.zip\r\n' + hashlib.sha256(raw).hexdigest() + '  PokemonTracker.exe\r\n').encode()


class InstallerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.exe = self.root / 'PokemonTracker.exe'
        self.exe.write_bytes(b'viejo')
        self.asked = []
        self.files = {'SHA256SUMS.txt': sums(NEW), 'PokemonTracker.exe': NEW}
        self.trials = []
        self.works = True
        self.installer = self.make()

    def make(self, program=None, current='1.8.0'):
        def trial(path):
            self.trials.append(path.read_bytes())
            for name in ('layout', 'sprites_personalizados'):  # the real EXE creates them when it starts
                (path.parent / name).mkdir()
            return self.works
        return UpdateInstaller(self.exe if program is None else program, current, self.open, trial)

    def open(self, url):
        self.asked.append(url)
        found = self.files[url.rsplit('/', 1)[1]]
        if isinstance(found, Exception):
            raise found
        return found if isinstance(found, Response) else Response(found)

    def finish(self, version='1.9.0'):
        self.installer.download(version)
        self.installer._thread.join(20)
        return self.installer.status()

    def names(self):
        return sorted(p.name for p in self.root.iterdir())

    def test_download_check_and_swap(self):
        self.assertEqual(self.finish()['state'], 'ready')
        self.assertEqual(self.asked, [update_install.DOWNLOADS + 'v1.9.0/' + name for name in ('SHA256SUMS.txt', 'PokemonTracker.exe')])
        self.assertEqual(self.trials, [NEW])
        self.assertEqual(self.exe.read_bytes(), b'viejo', 'descargar no cambia nada')
        self.assertEqual(self.installer.install(), self.exe)
        self.assertEqual(self.exe.read_bytes(), NEW)
        self.assertEqual((self.root / 'PokemonTracker.anterior.exe').read_bytes(), b'viejo')
        self.assertEqual(self.names(), ['PokemonTracker.anterior.exe', 'PokemonTracker.exe'])

    def test_anything_wrong_keeps_the_current_program(self):
        cases = {'otra huella': {'SHA256SUMS.txt': sums(b'otro')}, 'sin huella': {'SHA256SUMS.txt': b'nada'},
                 'cortada': {'PokemonTracker.exe': NEW[:-1]}, 'enorme': {'PokemonTracker.exe': Response(NEW, update_install.MAX_EXE + 1)},
                 'sin red': {'PokemonTracker.exe': OSError('x')}}
        good = dict(self.files)
        for name, change in cases.items():
            with self.subTest(name):
                self.files = {**good, **change}
                status = self.finish()
                self.assertEqual(status['state'], 'error')
                self.assertTrue(status['error'])
                with self.assertRaises(ValueError):
                    self.installer.install()
                self.assertEqual((self.names(), self.exe.read_bytes()), (['PokemonTracker.exe'], b'viejo'))
        self.assertEqual(self.trials, [], 'nunca se abre un archivo sin comprobar')
        self.files, self.works = good, False
        self.assertIn('no pudo arrancar', self.finish()['error'])
        self.assertEqual(self.names(), ['PokemonTracker.exe'])
        self.works = True
        self.assertEqual(self.finish()['state'], 'ready', 'se puede reintentar')

    def test_a_file_changed_after_the_check_is_not_installed(self):
        self.finish()
        (self.installer.stage / 'PokemonTracker.exe').write_bytes(b'cambiado')
        with self.assertRaises(ValueError):
            self.installer.install()
        self.assertEqual(self.exe.read_bytes(), b'viejo')

    def test_failed_swap_returns_the_previous_program(self):
        self.finish()
        real = update_install.os.replace

        def replace(source, target):
            if Path(source).parent.name == update_install.STAGE:
                raise PermissionError
            real(source, target)
        with patch.object(update_install.os, 'replace', replace), self.assertRaises(ValueError):
            self.installer.install()
        self.assertEqual(self.exe.read_bytes(), b'viejo')

    def test_only_newer_versions_of_a_packaged_program(self):
        for version in ('1.8.0', '1.7.9', None, '../../x', 'v2'):
            with self.assertRaises(ValueError):
                self.installer.download(version)
        source = UpdateInstaller(None, '1.8.0', self.open)
        self.assertFalse(source.status()['available'])
        with self.assertRaises(ValueError):
            source.download('1.9.0')
        self.assertEqual(self.asked, [])

    def test_leftovers_are_removed_but_not_other_files(self):
        self.installer.stage.mkdir()
        (self.installer.stage / 'PokemonTracker.exe.part').write_bytes(b'x')
        (self.installer.stage / 'mio.txt').write_text('x')
        self.make()
        self.assertEqual([p.name for p in self.installer.stage.iterdir()], ['mio.txt'])

    def test_only_github_addresses(self):
        for url in ('https://github.com/a', 'https://release-assets.githubusercontent.com/a?b=c'):
            self.assertTrue(trusted(url))
        for url in ('http://github.com/a', 'https://github.com.malo.es/a', 'https://malogithubusercontent.com/a',
                    'https://github.com@malo.es/a', 'file:///c:/a'):
            self.assertFalse(trusted(url), url)
        with self.assertRaises(ValueError):
            update_install.open_download('https://malo.es/PokemonTracker.exe')
        with self.assertRaises(ValueError):
            update_install._GitHubOnly().redirect_request(None, None, 302, '', {}, 'https://malo.es/x')

    def test_hash_line_and_environment(self):
        self.assertEqual(expected_hash(sums(NEW)), hashlib.sha256(NEW).hexdigest())
        with patch.dict('os.environ', {'_PYI_ARCHIVE_FILE': 'x', '_MEIPASS2': 'y', 'NORMAL': 'z'}):
            env = clean_environment(LOCALAPPDATA='d')
        self.assertFalse(any(k.startswith(('_PYI', '_MEI')) for k in env))
        self.assertEqual((env['NORMAL'], env['LOCALAPPDATA'], env['PYINSTALLER_RESET_ENVIRONMENT']), ('z', 'd', '1'))


class BackendTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.backend = LocalBackend(self.root / 'runtime', 'principal').start()
        self.addCleanup(lambda: self.backend.close())
        self.exe = self.root / 'PokemonTracker.exe'
        self.exe.write_bytes(b'viejo')
        files = {'SHA256SUMS.txt': sums(NEW), 'PokemonTracker.exe': NEW}
        self.backend.installer = UpdateInstaller(self.exe, '1.0.0', lambda url: Response(files[url.rsplit('/', 1)[1]]), lambda path: True)
        self.backend.updates._result = {'latest': '99.0.0', 'url': 'x', 'checked_at': None}
        self.closed = threading.Event()
        self.backend.close_window = self.closed.set

    def ask(self, body=None, token=None):
        import json
        from urllib.error import HTTPError
        from urllib.request import Request, urlopen
        data = None if body is None else json.dumps(body).encode()
        request = Request(self.backend.url + 'api/update', data, {'X-Tracker-Token': self.backend.token if token is None else token})
        try:
            with urlopen(request, timeout=10) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            with error:
                return error.code, json.loads(error.read() or b'{}')

    def ready(self):
        self.assertEqual(self.ask({'action': 'download'})[0], 200)
        for _ in range(200):
            if self.ask()[1]['install']['state'] not in ('downloading', 'checking'):
                break
            time.sleep(.05)
        self.assertEqual(self.ask()[1]['install']['state'], 'ready')

    def test_download_then_restart(self):
        self.assertEqual(self.ask({'action': 'download'}, 'otro')[0], 403)
        self.assertEqual(self.ask({'action': 'install'})[0], 400)
        self.assertEqual(self.ask({'action': 'otra'})[0], 400)
        self.assertIsNone(self.backend.restart_program)
        self.ready()
        status, result = self.ask({'action': 'install'})
        self.assertEqual((status, result['install']['state']), (200, 'installed'))
        self.assertEqual(self.backend.restart_program, self.exe)
        self.assertTrue(self.closed.wait(5), 'la ventana se cierra después de responder')
        self.assertEqual(self.exe.read_bytes(), NEW)

    def test_another_open_window_stops_it(self):
        self.ready()
        with acquire_profile_lock(self.backend.lock_home, 'window-segundo-jugador'):
            status, result = self.ask({'action': 'install'})
        self.assertEqual(status, 400)
        self.assertIn('otra ventana', result['error'])
        self.assertEqual(self.exe.read_bytes(), b'viejo')

    def test_without_a_copy_of_the_run_nothing_changes(self):
        self.ready()
        with patch.object(self.backend.backups, 'create', side_effect=OSError):
            self.assertEqual(self.ask({'action': 'install'})[0], 400)
        self.assertEqual(self.exe.read_bytes(), b'viejo')
        self.assertIsNone(self.backend.restart_program)


if __name__ == '__main__':
    unittest.main()
