"""Data folder of the Windows application: location, first import and one owner per run and window."""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from . import diaglog
from .custom_sprites import IMPORTED_LIST, import_portable_sprites
from .layout_export import layout_directory
from .run_profiles import RunProfileStore, acquire_run_lock

APP_NAME = 'PokemonTracker'
PROFILE_CHOICES = ('principal', 'segundo-jugador')  # Internal only; never shown in the UI.


def app_home(env=None):
    """Writable data home, independent of the immutable PyInstaller bundle."""
    env = os.environ if env is None else env
    base = env.get('LOCALAPPDATA')
    if base:
        return Path(base) / APP_NAME
    return Path.home() / '.pokemon-tracker'


def legacy_runtime_candidates(executable=None):
    """Identify nearby source checkouts; never guess another app's credentials."""
    executable = Path(executable or sys.executable).resolve()
    # Covers <repo>/dist/PokemonTracker/PokemonTracker.exe when built locally.
    dirs = [executable.parent, *list(executable.parents)[:4]]
    # Downloaded ZIP is often a sibling of an existing NuzlockeTracker checkout.
    for parent in (executable.parent, *list(executable.parents)[:2]):
        dirs.extend((parent / 'NuzlockeTracker', parent / 'Pokemon_Tracker'))
    seen = set()
    for directory in dirs:
        source = directory / 'runtime'
        if source in seen:
            continue
        seen.add(source)
        if (directory / 'server.py').is_file() and source.is_dir():
            yield source


def import_legacy_runtime(source, destination):
    """Copy an entire local runtime without overwriting any existing profile."""
    source = Path(source).expanduser().resolve()
    destination = Path(destination).expanduser()
    if not source.is_dir() or not any((source / name).exists() for name in
        ('state.json', 'profiles', 'companion-credentials.json',
         'pk3ds-templates.json', 'session-profile.json')):
        raise ValueError('Elige la carpeta runtime del tracker anterior.')
    if destination.exists():
        raise FileExistsError('Ya hay una sesión local; no se sobrescribirá.')
    if source == destination.resolve():
        raise ValueError('La carpeta elegida ya es el destino.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    # A complete copy preserves per-profile Soul Link tokens and saved Pokémon.
    shutil.copytree(source, destination, symlinks=False)
    return destination


def auto_migrate_local_checkout(home, executable=None):
    """Only auto-import when the EXE is actually inside the previous checkout."""
    dest = Path(home) / 'runtime'
    if dest.exists():
        return False
    for source in legacy_runtime_candidates(executable):
        import_legacy_runtime(source, dest)
        return True
    return False


def acquire_profile_lock(home, profile):
    """Prevent concurrent writes from two windows using the same profile."""
    return acquire_run_lock(home, profile)


def automatic_profile(home):
    """First window uses existing primary session; second uses the other.

    Keep both Soul Link profiles and cache files, but no player chooser.
    """
    for profile in PROFILE_CHOICES:
        try:
            lock = acquire_profile_lock(home, profile)
            return profile, lock
        except RuntimeError:
            continue
    raise RuntimeError('Ya hay dos ventanas de Pokémon Tracker abiertas.')


def automatic_session(home):
    """Reserve a window's OBS output separately from its changeable run."""
    store = RunProfileStore(Path(home) / 'runtime')
    for slot in PROFILE_CHOICES:
        try:
            slot_lock = acquire_profile_lock(home, 'window-' + slot)
        except RuntimeError:
            continue
        available = [p['id'] for p in store.profiles()]
        candidates = dict.fromkeys([p for p in [slot, *PROFILE_CHOICES, *available] if p in available])
        for profile in candidates:
            lock = None
            try:
                lock = acquire_profile_lock(home, profile)
                store.require(profile)
                return profile, lock, slot, slot_lock
            except (RuntimeError, ValueError):
                if lock:
                    lock.close()
                continue
        slot_lock.close()
    raise RuntimeError('Ya hay dos ventanas de Pokémon Tracker abiertas.')


def custom_sprites_folder(home):
    """Fixed folder for the player's sprites; an update never moves it."""
    folder = home / 'sprites_personalizados'
    folder.mkdir(parents=True, exist_ok=True)
    try:
        count = import_portable_sprites(layout_directory(home).parent / 'sprites_personalizados', folder, home / IMPORTED_LIST)
        if count:
            diaglog.get('app').info('Sprites copiados a la carpeta fija: %d', count)
    except OSError as exc:  # Full disk or a locked file: tried again next time.
        diaglog.get('app').warning('No se pudieron copiar los sprites: %s', type(exc).__name__)
    return folder
