"""Windows desktop launcher: native WebView2 window over the existing localhost tracker.

This entry point is bundled as PokemonTracker.exe. The legacy server.py and
browser/.bat workflow remain supported until native builds are validated.
"""
from __future__ import annotations

import argparse
import json
import sys
import traceback
from pathlib import Path
from urllib.request import urlopen

from server import runtime_directory
from tracker import __version__, diaglog
from tracker.desktop_backend import LocalBackend
from tracker.desktop_export import DesktopExportApi
from tracker.desktop_home import (PROFILE_CHOICES, acquire_profile_lock, app_home, auto_migrate_local_checkout,
                                  automatic_session, custom_sprites_folder)
from tracker.layout_export import layout_directory
from tracker.preview_mode import preview_home
from tracker.update_install import relaunch


def smoke_test_native():
    """Load the SAME .NET/WinForms backend used by the real window.

    In particular this detects pythonnet / Python.Runtime.dll packaging failures
    that an HTTP-only smoke test misses. No windows are opened by this check.
    """
    if sys.platform == 'win32' and getattr(sys, 'frozen', False):
        import webview.platforms.winforms as winforms
        if not hasattr(winforms, 'BrowserView'):
            raise RuntimeError('Backend gráfico WinForms incompleto')
    return True


def smoke_test(backend):
    """CI check on Windows: verify actual frozen HTTP/resources without opening a GUI."""
    for endpoint in ('', 'app.js', 'app-icon.png', 'style.css', 'api/state',
                     'api/session', 'api/templates', 'api/routes',
                     'overlay', 'overlay/editor', 'overlay.js',
                     'overlay.css','api/overlay/public','api/overlay/settings'):
        with urlopen(backend.url + endpoint, timeout=12) as response:
            assert response.status == 200, endpoint
            data=response.read(120)
            assert data, endpoint
            if endpoint == 'app-icon.png':
                assert data.startswith(b'\x89PNG\r\n\x1a\n'), 'Icono PNG inválido'
    with urlopen(backend.url + 'api/session', timeout=12) as response:
        session = json.load(response)
    assert session['profile'] == backend.profile
    assert len(list(backend.layout_path.glob('pokemon_*.png'))) == 6
    return True


def message_error(message):
    if sys.platform == 'win32':
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, str(message),
              'Pokémon Tracker', 0x10)
    else:
        print(message, file=sys.stderr)


def create_desktop_window(backend, webview):
    """Expose only a plain function; never let pywebview traverse the backend.

    Passing DesktopExportApi as js_api freezes WebView2 initialization:
    pywebview recursively inspects public attributes and follows the attached
    TrackerService and Window object. A narrow window.expose callback does
    not inspect its closure and preserves the same JS API name.
    """
    export_api = DesktopExportApi(backend.service)

    def save_export(kind, image=None):
        # Profiles swap the service without rebuilding the native window.
        export_api.service = backend.service
        export_api.overlay = getattr(backend, 'overlay', None)
        return export_api.save_export(kind) if image is None else export_api.save_export(kind, image)

    window = webview.create_window('Pokémon Tracker', backend.url,
                                  width=1220, height=850,
                                  min_size=(820, 560),
                                  background_color='#15191e')
    export_api.window = window
    window.expose(save_export)
    backend.close_window = window.destroy
    return window


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile', choices=PROFILE_CHOICES, default=None,
                        help='Perfil interno opcional para usos avanzados.')
    parser.add_argument('--smoke-test', action='store_true',
                        help='Solo para validar la compilación en CI.')
    opts = parser.parse_args(argv)
    try:
        preview = preview_home()
        home = preview if preview is not None else app_home()
        home.mkdir(parents=True, exist_ok=True)
    except (OSError, ValueError) as error:
        message_error(str(error))
        return 1
    backend = None
    locked = None
    slot_lock = None
    program = Path(sys.executable).resolve() if getattr(sys, 'frozen', False) and preview is None and not opts.smoke_test else None
    try:
        if not opts.smoke_test and preview is None:
            auto_migrate_local_checkout(home)
        if opts.profile:
            profile = opts.profile
            slot = profile
            locked = acquire_profile_lock(home, profile)
        elif opts.smoke_test:
            profile = 'principal'
            slot = profile
            locked = acquire_profile_lock(home, profile)
        else:
            profile, locked, slot, slot_lock = automatic_session(home)
        # One log per window slot: two simultaneous windows never share a file.
        diaglog.setup(home / 'logs', slot)
        diaglog.get('app').info('Inicio Pokémon Tracker %s · Python %s · ventana %s',
                                __version__, sys.version.split()[0], slot)
        backend = LocalBackend(
            runtime_directory(home, None if profile == 'principal' else profile),
            profile, layout_path=layout_directory(home, slot),
            sprite_cache=home / 'sprite-cache',
            custom_dir=custom_sprites_folder(home),
            profile_lock=locked, slot_profile=slot, slot_lock=slot_lock,
            check_updates=not opts.smoke_test and preview is None, program=program
        ).start()
        if opts.smoke_test:
            smoke_test(backend)
            smoke_test_native()
            return 0
        # Deliberately lazy: CI smoke test does not require installed WebView2.
        import webview
        create_desktop_window(backend, webview)
        webview.start(gui='edgechromium', debug=False)
        return 0
    except Exception as error:
        # Error logs are local, never sent to GitHub or the cloud.
        diaglog.get('app').exception('La aplicación se cerró por un error')
        (home / 'desktop-error.log').write_text(traceback.format_exc(),
                                                 encoding='utf-8')
        message_error(str(error) + '\n\nDetalles en ' + str(home / 'desktop-error.log'))
        return 1
    finally:
        if backend:
            backend.close()
        if locked:
            locked.close()
        if slot_lock:
            slot_lock.close()
        diaglog.close()
        if backend and backend.restart_program:
            try:
                relaunch(backend.restart_program)
            except OSError:
                message_error('La actualización está instalada. Abre PokemonTracker.exe de nuevo.')


if __name__ == '__main__':
    raise SystemExit(main())
