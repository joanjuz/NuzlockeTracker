"""Download a published version, check it and swap the portable EXE.

Nothing happens without two actions from the user: download, then restart.
The new EXE is taken only from this repository's releases, must match the
SHA-256 published with it and must start on its own before replacing anything.
The previous EXE stays next to it as PokemonTracker.anterior.exe.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from tracker import __version__, diaglog

from .updates import parse_version

DOWNLOADS = 'https://github.com/joanjuz/NuzlockeTracker/releases/download/'
ASSET = 'PokemonTracker.exe'
SUMS = 'SHA256SUMS.txt'
STAGE = 'actualizacion-pendiente'
MAX_EXE = 200_000_000
MIN_EXE = 1_000_000
TIMEOUT = 30.0
TRIAL_SECONDS = 120
_SUM_LINE = re.compile(r'([0-9a-f]{64}) [ *]PokemonTracker\.exe')
log = diaglog.get('updates')


def trusted(url: str) -> bool:
    parts = urlsplit(url)
    host = parts.hostname or ''
    return parts.scheme == 'https' and (host == 'github.com' or host.endswith('.githubusercontent.com'))


class _GitHubOnly(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not trusted(newurl):
            raise ValueError('La descarga se desvió a otro sitio.')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_download(url: str) -> Any:
    if not trusted(url):
        raise ValueError('Dirección de descarga inválida.')
    return build_opener(_GitHubOnly()).open(Request(url, headers={'User-Agent': f'PokemonTracker/{__version__}'}), timeout=TIMEOUT)


def expected_hash(raw: bytes) -> str:
    for line in raw.decode('utf-8-sig', 'replace').splitlines():
        match = _SUM_LINE.fullmatch(line.strip().lower().replace('pokemontracker.exe', ASSET))
        if match:
            return match[1]
    raise ValueError('La versión publicada no incluye la huella del programa.')


def file_hash(path: Path) -> str:
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def clean_environment(**extra: str) -> dict[str, str]:
    """A packaged program must not inherit the unpacked folder of this one."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('_PYI', '_MEI'))}
    return {**env, 'PYINSTALLER_RESET_ENVIRONMENT': '1', **extra}


def trial_run(program: Path) -> bool:
    """Start the new EXE with its own self-check and an empty data folder."""
    with tempfile.TemporaryDirectory(prefix='tracker-prueba-', ignore_cleanup_errors=True) as data:
        process = subprocess.Popen([str(program), '--smoke-test', '--profile', 'principal'], cwd=program.parent,
                                   env=clean_environment(LOCALAPPDATA=data, POKEMON_TRACKER_NO_UPDATE_CHECK='1'))
        try:
            return process.wait(TRIAL_SECONDS) == 0
        except subprocess.TimeoutExpired:
            if sys.platform == 'win32':  # The packaged EXE runs as two processes.
                subprocess.run(['taskkill', '/T', '/F', '/PID', str(process.pid)], capture_output=True, check=False)
            process.kill()
            process.wait(10)
            return False


def relaunch(program: Path) -> None:
    subprocess.Popen([str(program)], cwd=program.parent, env=clean_environment(), close_fds=True)


class UpdateInstaller:
    """State of the update shown in the window. One per process."""

    def __init__(self, program: str | os.PathLike[str] | None, current: str = __version__,
                 opener: Callable[[str], Any] = open_download, trial: Callable[[Path], bool] = trial_run) -> None:
        self.program = Path(program) if program is not None else None
        self.current, self.opener, self.trial = current, opener, trial
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._hash = ''
        self._state: dict[str, Any] = {'state': 'idle', 'version': None, 'percent': 0, 'error': ''}
        if self.program is not None:  # Left over from an update that was never finished.
            self._discard()

    @property
    def stage(self) -> Path:
        assert self.program is not None
        return self.program.parent / STAGE

    @property
    def previous(self) -> Path:
        assert self.program is not None
        return self.program.with_name(self.program.stem + '.anterior.exe')

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {'available': self.program is not None, **self._state}

    def _set(self, **changes: Any) -> None:
        with self._lock:
            self._state.update(changes)

    def _discard(self) -> None:
        # Only what this class puts there; the folder goes away when it is empty.
        for name in (ASSET, ASSET + '.part'):
            try:
                (self.stage / name).unlink(missing_ok=True)
            except OSError:
                pass
        shutil.rmtree(self.stage / 'layout', ignore_errors=True)  # written by the trial run
        for folder in (self.stage / 'sprites_personalizados', self.stage):  # only when empty
            try:
                folder.rmdir()
            except OSError:
                pass

    def download(self, version: Any) -> None:
        wanted, current = parse_version(version), parse_version(self.current)
        if self.program is None:
            raise ValueError('Esta copia del Tracker no se puede actualizar sola. Usa el enlace de descarga.')
        if wanted is None or current is None or wanted <= current:
            raise ValueError('No hay una versión más nueva que instalar.')
        text = '.'.join(map(str, wanted))
        with self._lock:
            if self._state['state'] in ('downloading', 'checking'):
                return
            self._state.update(state='downloading', version=text, percent=0, error='')
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, args=(text,), name='tracker-update', daemon=True)
            self._thread.start()

    def _run(self, version: str) -> None:
        try:
            self._fetch(version)
            self._set(state='checking', percent=100)
            if not self.trial(self.stage / ASSET):
                raise ValueError('La versión nueva no pudo arrancar en este equipo. No se ha cambiado nada.')
            if self._stop.is_set():
                raise ValueError('Actualización cancelada.')
            self._set(state='ready')
            log.info('Versión %s descargada y comprobada', version)
        except Exception as exc:  # noqa: BLE001 - an update must never break the running window
            log.warning('Actualización fallida: %s: %s', type(exc).__name__, str(exc)[:200])
            self._discard()
            self._set(state='error', error=str(exc) if isinstance(exc, ValueError) else
                      'No se pudo descargar la actualización. Comprueba tu conexión, el espacio libre y los permisos de la carpeta.')

    def _fetch(self, version: str) -> None:
        base = f'{DOWNLOADS}v{version}/'
        with self.opener(base + SUMS) as response:
            self._hash = expected_hash(response.read(10_000))
        self._discard()
        self.stage.mkdir(exist_ok=True)
        part = self.stage / (ASSET + '.part')
        digest, size = hashlib.sha256(), 0
        with self.opener(base + ASSET) as response, part.open('wb') as output:
            length = response.headers.get('Content-Length') or ''
            total = int(length) if length.isdigit() else 0
            if total > MAX_EXE:
                raise ValueError('La descarga es demasiado grande.')
            while block := response.read(256 * 1024):
                if self._stop.is_set():
                    raise ValueError('Actualización cancelada.')
                size += len(block)
                if size > MAX_EXE:
                    raise ValueError('La descarga es demasiado grande.')
                digest.update(block)
                output.write(block)
                if total:
                    self._set(percent=min(99, size * 100 // total))
            output.flush()
            os.fsync(output.fileno())
        if size < MIN_EXE or digest.hexdigest() != self._hash:
            raise ValueError('La descarga no coincide con la versión publicada. No se ha cambiado nada; vuelve a intentarlo.')
        os.replace(part, self.stage / ASSET)

    def install(self) -> Path:
        """Swap the files. Windows lets a running EXE be renamed, not overwritten."""
        with self._lock:
            if self.program is None or self._state['state'] != 'ready':
                raise ValueError('Primero descarga la actualización.')
            new = self.stage / ASSET
            try:
                intact = file_hash(new) == self._hash
            except OSError:
                intact = False
            if not intact:
                self._state.update(state='error', error='El archivo descargado cambió. Vuelve a descargarlo.')
                raise ValueError(self._state['error'])
            try:
                os.replace(self.program, self.previous)
            except OSError:
                raise ValueError('No se pudo sustituir el programa. Cierra las demás ventanas del Tracker y vuelve a intentarlo.') from None
            try:
                os.replace(new, self.program)
            except OSError:
                os.replace(self.previous, self.program)
                raise ValueError('No se pudo sustituir el programa. Sigues con la versión actual.') from None
            self._state.update(state='installed')
        self._discard()
        log.info('Versión %s instalada; la anterior queda en %s', self._state['version'], self.previous.name)
        return self.program

    def close(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None and self.status()['state'] == 'downloading':
            thread.join(timeout=2)
