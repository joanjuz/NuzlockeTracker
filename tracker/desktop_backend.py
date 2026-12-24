"""Services of one window: server, memory worker, Soul Link, OBS and the open run."""
from __future__ import annotations

import secrets
import threading
from contextlib import nullcontext
from pathlib import Path

from companion.sync import CompanionSync
from server import FixedOverlayAddress, RemoteOverlayShare, TrackerHTTPServer, make_handler

from . import diaglog
from .backups import BackupStore, write_run
from .desktop_home import acquire_profile_lock
from .layout_export import PartyLayoutExporter
from .overlay import OverlayManager
from .run_profiles import RunProfileStore
from .service import TrackerService
from .update_install import UpdateInstaller
from .updates import CACHE_NAME as UPDATE_CACHE_NAME, UpdateChecker

BACKUP_SECONDS = 30 * 60

# Same exclusive-bind server as server.py (no SO_REUSEADDR on Windows).
LocalHTTPServer = TrackerHTTPServer


class LocalBackend:
    """Start/stop the same tracker core as server.py, without an external browser."""
    def __init__(self, runtime, profile, layout_path=None, sprite_cache=None, custom_dir=None,
                 profile_lock=None, slot_profile=None, slot_lock=None, check_updates=False, program=None):
        self.runtime = Path(runtime)
        self.profile = profile
        base = self.runtime if profile == 'principal' else self.runtime.parent.parent
        self.profiles = RunProfileStore(base)
        self.lock_home = base.parent
        self.backups = BackupStore(base.parent / 'copias')
        self.backup_error = ''
        self.backup_stop = threading.Event()
        self.backup_thread = None
        self.profile_lock = profile_lock
        self.request_lock = threading.RLock()
        self.slot_profile = slot_profile or ('principal' if profile == 'principal' else 'segundo-jugador')
        self.slot_lock = slot_lock
        self.token = secrets.token_urlsafe(32)
        self.layout_path = Path(layout_path) if layout_path else self.runtime.parent / 'layout'
        self.sprite_cache = Path(sprite_cache) if sprite_cache else self.runtime.parent / 'sprite-cache'
        self.custom_dir = Path(custom_dir) if custom_dir else self.layout_path.parent / 'sprites_personalizados'
        self.layout = None
        self.overlay = None
        self.remote_share = None
        # Per window, not per run: switching runs keeps the OBS address.
        window = 1 if self.slot_profile == 'principal' else 2
        self.window_dir = base / 'obs' / f'ventana-{window}'
        self.obs_address = FixedOverlayAddress(window)
        self.service = None
        self.companion = None
        self.server = None
        self.worker = None
        self.http_thread = None
        # One checker per process: survives profile switches (it lives outside
        # _start_services) and only reaches the network when check_updates.
        self.updates = UpdateChecker(base / UPDATE_CACHE_NAME, enabled=check_updates)
        self.installer = UpdateInstaller(program)
        self.close_window = None  # set by create_desktop_window
        self.restart_program = None  # EXE to open once everything here is closed

    @property
    def url(self):
        return f'http://127.0.0.1:{self.server.server_port}/'

    def start(self):
        if self.profile_lock is None:
            self.profile_lock = acquire_profile_lock(self.lock_home, self.profile)
        try:
            if self.slot_lock is None:
                self.slot_lock = acquire_profile_lock(self.lock_home, 'window-' + self.slot_profile)
        except Exception:
            self.profile_lock.close()
            self.profile_lock = None
            raise
        self._start_services()
        handler = self._handler()
        # Stable URL in OBS after restart, with a safe fallback if in use.
        preferred_port = 8765 if self.slot_profile == 'principal' else 8766
        try:
            self.server = LocalHTTPServer(('127.0.0.1', preferred_port), handler)
        except OSError:
            self.server = LocalHTTPServer(('127.0.0.1', 0), handler)
        self.http_thread = threading.Thread(target=self.server.serve_forever,
                                             name='tracker-http', daemon=True)
        self.http_thread.start()
        self.obs_address.start(handler)
        self.remote_share.restore()
        self.updates.start()
        self.backup_thread = threading.Thread(target=self._backup_loop, name='tracker-backups', daemon=True)
        self.backup_thread.start()
        return self

    def _run_name(self, ident):
        return next((p['name'] for p in self.profiles.profiles() if p['id'] == ident), ident)

    def _copy_run(self, kind):
        # The same locks as every write, so all files belong to one moment.
        with self.service.condition if self.service else nullcontext():
            return self.backups.create(self.profile, self._run_name(self.profile), self.runtime, kind)

    def _automatic_backup(self):
        """Best effort: a full disk must not stop the run from opening."""
        try:
            self._copy_run('auto')
            self.backup_error = ''
        except OSError as exc:
            self.backup_error = 'No se pudo guardar la última copia automática. Comprueba el espacio libre.'
            diaglog.get('backups').warning('automatic copy failed: %s', type(exc).__name__)

    def _backup_loop(self):
        while not self.backup_stop.wait(BACKUP_SECONDS):
            with self.request_lock:
                if not self.backup_stop.is_set():
                    self._automatic_backup()

    def update_status(self):
        return {**self.updates.status(), 'install': self.installer.status()}

    def download_update(self):
        self.installer.download(self.updates.status()['latest'])
        return self.update_status()

    def install_update(self):
        """Copy the run, swap the EXE and close; main() opens the new one."""
        with self.request_lock:
            other = 'segundo-jugador' if self.slot_profile == 'principal' else 'principal'
            try:
                acquire_profile_lock(self.lock_home, 'window-' + other).close()
            except RuntimeError:
                raise ValueError('Cierra la otra ventana del Tracker antes de actualizar.') from None
            self._automatic_backup()
            if self.backup_error:
                raise ValueError('No se pudo guardar una copia de la partida. No se ha cambiado nada.')
            self.restart_program = self.installer.install()
            if self.close_window is not None:
                # Let this answer reach the page first.
                timer = threading.Timer(1.0, self.close_window)
                timer.daemon = True
                timer.start()
            return self.update_status()

    def backups_status(self):
        with self.request_lock:
            known = {p['id'] for p in self.profiles.profiles()}
            deleted = [{'id': ident, 'name': copies[0]['name'], 'copies': copies}
                       for ident in self.backups.runs() if ident not in known
                       for copies in [self.backups.copies(ident)] if copies]
            return {'active': self.profile, 'copies': self.backups.copies(self.profile), 'deleted': deleted,
                    'folder': str(self.backups.root), 'error': self.backup_error}

    def create_backup(self):
        with self.request_lock:
            created = self._copy_run('manual')
            return {**self.backups_status(), 'created': created}

    def restore_backup(self, ident, copy):
        with self.request_lock:
            files = self.backups.load(ident, copy)  # Checked before touching anything.
            if ident != self.profile:
                if ident in {p['id'] for p in self.profiles.profiles()}:
                    raise ValueError('Abre esa partida antes de restaurar una de sus copias.')
                with acquire_profile_lock(self.lock_home, ident):
                    write_run(self.profiles.directory(ident), files)
                    if ident == 'principal':
                        self.profiles.restore_principal()
                return self.backups_status()
            shared = self.remote_share.status() if self.remote_share else {}
            self._stop_services()
            try:
                self._copy_run('restaurar')
                write_run(self.runtime, files)
            finally:
                # Whatever happened, the run opens again with what is on disk.
                self._start_services()
                self._publish_handler()
                self._restore_share(shared.get('ip') or '', shared.get('port'))
            return self.backups_status()

    def _handler(self):
        return make_handler(self.service, self.token, self.companion,
                            profile=self.profile, overlay=self.overlay,
                            share=self.remote_share, sprite_cache=self.sprite_cache,
                            profiles=self, updates=self.updates, layout=self.layout,
                            obs_address=self.obs_address)

    def _publish_handler(self):
        handler = self._handler()
        self.server.RequestHandlerClass = handler
        self.obs_address.set_handler(handler)

    def _start_services(self):
        if self.profile == 'principal':
            self.profiles.restore_principal()  # opened explicitly: list it again
        self._automatic_backup()
        self.service = TrackerService(self.runtime / 'state.json')
        self.companion = CompanionSync(self.service, self.runtime)
        self.overlay = OverlayManager(self.service, self.runtime, self.layout_path,custom_dir=self.custom_dir)
        self.remote_share = RemoteOverlayShare(
            self.service, self.overlay, preferred_port=8767 if self.slot_profile == 'principal' else 8768,
            sprite_cache=self.sprite_cache, memory=self.window_dir / 'vpn.json')
        self.worker = threading.Thread(target=self.service.run,
                                        name='tracker-memory', daemon=True)
        self.worker.start()
        self.companion.start()
        self.layout = PartyLayoutExporter(self.service, self.layout_path,
                                          cache_dir=self.sprite_cache,
                                          custom_dir=self.custom_dir,
                                          sprite_set=self.overlay.selected_sprite_set)
        self.layout.start()
        self.remote_share.layout = self.layout

    def profiles_status(self):
        with self.request_lock:
            return {'active': self.profile, 'profiles': self.profiles.profiles()}

    def create_profile(self, name):
        with self.request_lock:
            created = self.profiles.create(name)
            return {**self.profiles_status(), 'created': created['id']}

    def delete_profile(self, ident):
        with self.request_lock:
            if ident == self.profile:
                raise ValueError('Abre otra partida antes de eliminar la que estás usando.')
            self.backups.create(ident, self._run_name(ident), self.profiles.require(ident), 'eliminar')
            self.profiles.delete(ident)
            return self.profiles_status()

    def switch_profile(self, ident):
        with self.request_lock:
            runtime = self.profiles.require(ident)
            if ident == self.profile:
                if self.service.stop.is_set():
                    self._stop_services()
                    self._start_services()
                    self._publish_handler()
                return self.profiles_status()
            # Never disconnect the current game if another window owns the target.
            lock = acquire_profile_lock(self.lock_home, ident)
            try:
                # Another window may have deleted it while this one waited.
                runtime = self.profiles.require(ident)
            except Exception:
                lock.close()
                raise
            previous_runtime, previous_profile = self.runtime, self.profile
            previous_lock = self.profile_lock
            # OBS sources over the VPN must keep working after a run switch.
            shared = self.remote_share.status() if self.remote_share else {}
            try:
                self._stop_services()
            except Exception:
                lock.close()
                raise
            try:
                self.runtime, self.profile = runtime, ident
                self.profile_lock = lock
                self._start_services()
                self._publish_handler()
            except Exception:
                # Keep the current run recoverable after a failed target startup.
                # Do not release its lock or restart a service until all target
                # workers have actually stopped.
                self._stop_services()
                lock.close()
                self.runtime, self.profile = previous_runtime, previous_profile
                self.profile_lock = previous_lock
                self._start_services()
                self._publish_handler()
                self._restore_share(shared.get('ip') or '', shared.get('port'))
                raise
            self.profile_lock = lock
            if previous_lock:
                previous_lock.close()
            self._restore_share(shared.get('ip') or '', shared.get('port'))
            return self.profiles_status()

    def _restore_share(self, ip, port=None):
        if not self.remote_share:
            return
        if not ip:
            self.remote_share.restore()  # Still waiting for its VPN address.
            return
        # Same port first, so existing OBS VPN sources keep their address.
        if type(port) is int and 0 < port < 65536:
            self.remote_share.preferred_port = port
        try:
            self.remote_share.configure(True, ip)
        except (OSError, ValueError):
            pass  # The switch succeeded; the editor shows the share as off.

    def _stop_services(self):
        if self.service:
            self.service.stop.set()
            with self.service.condition:
                self.service.condition.notify_all()
        if self.remote_share:
            self.remote_share.close()
        if self.layout:
            self.layout.close()
        if self.companion:
            self.companion.close()
        if self.worker:
            self.worker.join(timeout=12)
        for worker in (self.worker, getattr(self.layout, 'thread', None),
                       getattr(self.companion, 'thread', None)):
            if worker and worker.is_alive():
                raise RuntimeError('La conexión no pudo cerrarse. Cierra y vuelve a abrir la aplicación antes de cambiar de partida.')
        if self.service:
            # A request served after the worker stopped (e.g. template import)
            # may leave a coalesced state.json write pending.
            self.service.flush_state(force=True)

    def close(self):
        self.backup_stop.set()
        self.updates.close()
        self.installer.close()
        self.obs_address.close()
        self._stop_services()
        if self.server:
            if self.http_thread and self.http_thread.is_alive():
                self.server.shutdown()
            self.server.server_close()
        if self.http_thread:
            self.http_thread.join(timeout=4)
        if self.profile_lock:
            self.profile_lock.close()
            self.profile_lock = None
        if self.slot_lock:
            self.slot_lock.close()
            self.slot_lock = None
