"""Dated copies of each run, kept outside runtime/ so deleting a run keeps them.

Only the adventure and its settings are copied. Soul Link files (credentials,
identity and room) are never included, and restoring leaves them untouched.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

from . import __version__
from .progress import RunProgress
from .run_profiles import valid_profile_id

FORMAT = 'progressive-tracker-copy'
MANIFEST = 'copia.json'
KINDS = ('auto', 'manual', 'restaurar', 'eliminar')
COPY_ID = re.compile(r'(\d{8}-\d{6})(?:-(\d{1,3}))?-(' + '|'.join(KINDS) + ')')
# An allowlist: a new file with credentials can never end up in a copy by accident.
FILES = re.compile(r'(?:state|state(?:-[a-z0-9-]+)?-(?:progress|virtual-teams|level-caps-source|level-caps-auto|rivals)'
                   r'|session-profile|run-profile|obs-overlay|obs-presets|pk3ds-templates|definitive-game-data|rom-data)\.json')
PROGRESS = re.compile(r'state(?:-[a-z0-9-]+)?-progress\.json')
# Rewritten while playing; on their own they do not justify another copy.
VOLATILE = ('state.json', 'session-profile.json')
MAX_FILE = 32_000_000
MAX_FILES = 200
KEEP_LATEST = 10
KEEP_DAYS = 30


def _digest(files: dict[str, bytes]) -> str:
    total = hashlib.sha256()
    for name in sorted(files):
        if name not in VOLATILE:
            total.update(name.encode() + b'\0' + hashlib.sha256(files[name]).digest())
    return total.hexdigest()


def _summary(files: dict[str, bytes]) -> dict[str, int]:
    totals = {'captures': 0, 'deaths': 0}
    for name, raw in files.items():
        if PROGRESS.fullmatch(name):
            try:
                data = json.loads(raw)
                totals['captures'] += len(data.get('encounters', {}))
                totals['deaths'] += len(data.get('deaths', {}))
            except (ValueError, TypeError, AttributeError):
                continue  # Still copied as it is; only the counters are missing.
    return totals


def read_run(directory: Path) -> dict[str, bytes]:
    if not directory.is_dir():
        return {}
    return {path.name: path.read_bytes() for path in sorted(directory.iterdir())
            if FILES.fullmatch(path.name) and path.is_file() and not path.is_symlink()}


def write_run(directory: Path, files: dict[str, bytes]) -> None:
    """Leave the run exactly as in `files`; on failure put back what was there."""
    before = read_run(directory)

    def apply(content: dict[str, bytes], old: dict[str, bytes]) -> None:
        for name, raw in content.items():
            temporary = directory / f'.{name}.restaurar'
            try:
                with open(temporary, 'wb') as handle:
                    handle.write(raw)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temporary, directory / name)
            finally:
                temporary.unlink(missing_ok=True)
        for name in old.keys() - content.keys():
            (directory / name).unlink(missing_ok=True)

    directory.mkdir(parents=True, exist_ok=True)
    try:
        apply(files, before)
    except OSError:
        apply(before, files)
        raise


class BackupStore:
    def __init__(self, root: str | os.PathLike[str]) -> None:
        self.root = Path(root)

    def _folder(self, ident: str) -> Path:
        if not valid_profile_id(ident):
            raise ValueError('Partida inválida.')
        return self.root / ident

    def _path(self, ident: str, copy: Any) -> Path:
        if not isinstance(copy, str) or COPY_ID.fullmatch(copy) is None:
            raise ValueError('Copia inválida.')
        return self._folder(ident) / (copy + '.zip')

    @staticmethod
    def _manifest(archive: zipfile.ZipFile) -> dict[str, Any]:
        if archive.getinfo(MANIFEST).file_size > 10_000:
            raise ValueError('La copia no es válida.')
        data = json.loads(archive.read(MANIFEST))
        if not isinstance(data, dict) or data.get('format') != FORMAT or data.get('version') != 1:
            raise ValueError('La copia no es válida o es de una versión más nueva.')
        return data

    def _ids(self, ident: str) -> list[str]:
        """Newest first; copies made within one second carry a counter."""
        folder = self._folder(ident)
        found = [match for path in (folder.glob('*.zip') if folder.is_dir() else ())
                 if (match := COPY_ID.fullmatch(path.stem))]
        return [match[0] for match in sorted(found, key=lambda m: (m[1], int(m[2] or 1)), reverse=True)]

    def copies(self, ident: str) -> list[dict[str, Any]]:
        """Newest first. Unreadable files are left in the folder and not offered."""
        found = []
        for copy in self._ids(ident):
            path = self._path(ident, copy)
            try:
                with zipfile.ZipFile(path) as archive:
                    data = self._manifest(archive)
                found.append({'id': path.stem, 'kind': path.stem.rsplit('-', 1)[1], 'name': str(data['name'])[:64],
                              'created': str(data['created'])[:32], 'digest': data['digest'], 'size': path.stat().st_size,
                              'captures': int(data['captures']), 'deaths': int(data['deaths'])})
            except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile):
                continue
        return found

    def runs(self) -> list[str]:
        if not self.root.is_dir():
            return []
        return sorted(p.name for p in self.root.iterdir() if p.is_dir() and valid_profile_id(p.name))

    def create(self, ident: str, name: str, directory: Path, kind: str) -> str | None:
        """Copy a run. None when there is nothing to save or, if automatic, nothing new."""
        folder, files = self._folder(ident), read_run(directory)
        if not files.keys() - {*VOLATILE, 'run-profile.json'}:
            return None
        digest = _digest(files)
        if kind == 'auto' and any(copy['digest'] == digest for copy in self.copies(ident)):
            return None
        now = datetime.now()
        stamp, counter = now.strftime('%Y%m%d-%H%M%S'), 1
        while any((folder / f'{stamp}-{other}.zip').exists() for other in KINDS):
            counter += 1
            stamp = now.strftime('%Y%m%d-%H%M%S') + f'-{counter}'
        target = folder / f'{stamp}-{kind}.zip'
        manifest = {'format': FORMAT, 'version': 1, 'app': __version__, 'name': name, 'digest': digest,
                    'created': now.isoformat(timespec='seconds'), **_summary(files)}
        folder.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix('.tmp')
        try:
            with open(temporary, 'wb') as handle:
                with zipfile.ZipFile(handle, 'w', zipfile.ZIP_DEFLATED) as archive:
                    archive.writestr(MANIFEST, json.dumps(manifest, ensure_ascii=False))
                    for file_name, raw in files.items():
                        archive.writestr(file_name, raw)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
        self._prune(ident)
        return target.stem

    def _prune(self, ident: str) -> None:
        """Keep every manual copy, the latest others and the last one of each recent day."""
        others = [copy for copy in self._ids(ident) if not copy.endswith('-manual')]
        by_day: dict[str, str] = {}
        for copy in others:
            by_day.setdefault(copy[:8], copy)
        keep = {*others[:KEEP_LATEST], *list(by_day.values())[:KEEP_DAYS]}
        for copy in others:
            if copy not in keep:
                try:
                    self._path(ident, copy).unlink(missing_ok=True)
                except OSError:
                    continue  # In use; the next copy tries again.

    def load(self, ident: str, copy: Any) -> dict[str, bytes]:
        """Read and check a whole copy before anything is replaced."""
        path = self._path(ident, copy)
        if not path.is_file():
            raise ValueError('Esa copia ya no existe.')
        try:
            with zipfile.ZipFile(path) as archive:
                self._manifest(archive)
                entries = [entry for entry in archive.infolist() if entry.filename != MANIFEST]
                if not entries or len(entries) > MAX_FILES or any(
                        FILES.fullmatch(entry.filename) is None or entry.file_size > MAX_FILE for entry in entries):
                    raise ValueError('contenido inesperado')
                files = {entry.filename: archive.read(entry) for entry in entries}
            for name, raw in files.items():
                data = json.loads(raw)
                if PROGRESS.fullmatch(name):
                    RunProgress.validated(data)
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError, zipfile.BadZipFile) as exc:
            raise ValueError('La copia está dañada. No se ha cambiado nada.') from exc
        return files
