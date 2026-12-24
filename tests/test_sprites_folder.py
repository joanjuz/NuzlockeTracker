"""Carpeta fija de sprites: copia única desde la carpeta que estaba junto al EXE."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tracker import desktop_home
from tracker.custom_sprites import IMPORTED_LIST, import_portable_sprites


class SpritesFolderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.old, self.home = self.root / 'app' / 'sprites_personalizados', self.root / 'datos'
        self.new, self.record = self.home / 'sprites_personalizados', self.home / IMPORTED_LIST
        self.new.mkdir(parents=True)
        for name in ('25.png', 'HD/25.gif', 'HD/objetos/leftovers.png', 'notas.txt', 'a/b/c/1.png'):
            path = self.old / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(name.encode())

    def copy(self):
        return import_portable_sprites(self.old, self.new, self.record)

    def files(self):
        return sorted(p.relative_to(self.new).as_posix() for p in self.new.rglob('*') if p.is_file())

    def test_copies_once_and_keeps_the_originals(self):
        self.assertEqual(self.copy(), 3)
        self.assertEqual(self.files(), ['25.png', 'HD/25.gif', 'HD/objetos/leftovers.png'])
        self.assertTrue((self.old / '25.png').is_file())
        (self.new / '25.png').unlink()
        self.assertEqual(self.copy(), 0, 'un sprite borrado no vuelve')
        (self.old / '94.png').write_bytes(b'x')
        self.assertEqual(self.copy(), 1, 'uno nuevo sí se copia')

    def test_never_overwrites(self):
        (self.new / '25.png').write_bytes(b'mio')
        self.assertEqual(self.copy(), 2)
        self.assertEqual((self.new / '25.png').read_bytes(), b'mio')

    def test_same_missing_or_damaged(self):
        self.assertEqual(import_portable_sprites(self.new, self.new, self.record), 0)
        self.assertEqual(import_portable_sprites(self.root / 'nada', self.new, self.record), 0)
        self.record.write_text('{', encoding='utf-8')
        self.assertEqual(self.copy(), 3)

    def test_a_failed_copy_is_retried_and_leaves_no_partial_file(self):
        with patch('tracker.custom_sprites.shutil.copy2', side_effect=OSError), self.assertRaises(OSError):
            self.copy()
        self.assertEqual(self.files(), [])
        self.assertEqual(self.copy(), 3)

    @unittest.skipUnless(hasattr(os, 'symlink'), 'sin enlaces')
    def test_links_are_ignored(self):
        try:
            os.symlink(self.root / 'app', self.old / 'enlace', target_is_directory=True)
        except OSError:
            self.skipTest('Windows no permite crear enlaces aquí')
        self.assertEqual(self.copy(), 3)

    def test_the_application_uses_the_fixed_folder(self):
        with patch.object(desktop_home, 'layout_directory', return_value=self.root / 'app' / 'layout'):
            self.assertEqual(desktop_home.custom_sprites_folder(self.home), self.new)
            self.assertIn('25.png', self.files())
            with patch.object(desktop_home, 'import_portable_sprites', side_effect=OSError):
                self.assertEqual(desktop_home.custom_sprites_folder(self.home), self.new, 'un fallo no impide abrir')


if __name__ == '__main__':
    unittest.main()
