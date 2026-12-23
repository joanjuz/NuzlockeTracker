"""Save portable backups through the native WebView2 file-picker.

The dialog decides the destination. Never expose an arbitrary file path via
HTTP or allow the browser to write a user-supplied path. Automatic runtime
saves remain independent of these optional user exports.
"""
from __future__ import annotations

import base64
import binascii
import json
import os
import tempfile
import threading
from datetime import datetime
from pathlib import Path

MAX_IMAGE = 16 * 1024 * 1024


def export_payload(service, kind):
    if kind == 'session':
        return service.session_export()
    if kind == 'diagnostic':
        return service.diagnostic_export()
    if kind == 'level_caps':
        return service.level_caps_export()
    raise ValueError('Tipo de exportación inválido')


def summary_image(encoded):
    """PNG drawn by the summary dialog, checked before it reaches the disk."""
    if not isinstance(encoded, str) or len(encoded) > MAX_IMAGE * 4 // 3 + 4:
        raise ValueError('La imagen no es válida')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError('La imagen no es válida') from None
    if not raw.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ValueError('La imagen no es válida')
    return raw


def write_export(destination, payload):
    """Write JSON (or PNG bytes) atomically in the user-selected directory."""
    path = Path(destination)
    suffix = '.png' if isinstance(payload, bytes) else '.json'
    if path.suffix.lower() != suffix:
        path = path.with_name(path.name + suffix)
    if not path.parent.is_dir():
        raise FileNotFoundError('La carpeta seleccionada ya no existe.')
    data = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False, indent=2).encode('utf-8')
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='wb', prefix='.tracker-',
                                         suffix='.tmp', dir=path.parent,
                                         delete=False) as output:
            temporary = Path(output.name)
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
    return path


class DesktopExportApi:
    """Methods exposed only to the local pywebview JS bridge."""
    def __init__(self, service, window=None, overlay=None):
        self.service = service
        self.window = window
        self.overlay = overlay  # OBS configuration export (kind 'obs')
        self.lock = threading.Lock()

    def save_export(self, kind, image=None):
        if kind not in ('session', 'diagnostic', 'obs', 'level_caps', 'summary'):
            return {'error': 'Exportación no permitida'}
        if kind == 'obs' and self.overlay is None:
            return {'error': 'La configuración de OBS no está disponible'}
        if not self.lock.acquire(blocking=False):
            return {'error': 'Ya existe un diálogo de guardado abierto'}
        try:
            import webview
            picture = summary_image(image) if kind == 'summary' else None
            if self.window is None:
                return {'error': 'La ventana todavía no está lista'}
            prefix = {'session': 'sesion', 'diagnostic': 'diagnostico', 'obs': 'configuracion_obs'}.get(kind)
            # The stage list gets a fixed, neutral name: no run name, no date.
            suggested = ('limites-de-nivel.json' if kind == 'level_caps' else 'resumen-aventura.png' if picture
                         else f'{prefix}_pokemon_{datetime.now():%Y%m%d_%H%M%S}.json')
            selected = self.window.create_file_dialog(
                webview.FileDialog.SAVE, save_filename=suggested,
                file_types=('Imagen PNG (*.png)',) if picture else ('Archivo JSON (*.json)',))
            if not selected:
                return {'cancelled': True}
            # pywebview returns one or more paths as tuple/list.
            destination = selected[0] if isinstance(selected, (tuple, list)) else selected
            if not isinstance(destination, str) or not destination.strip():
                return {'error': 'No se seleccionó un archivo válido'}
            payload = picture or (self.overlay.export_bundle() if kind == 'obs' else export_payload(self.service, kind))
            output = write_export(destination, payload)
            result = {'saved': True, 'name': output.name}
            if kind == 'obs' and payload.get('omitted'):
                result['omitted'] = list(payload['omitted'])  # too large for the bundle
            return result
        except (OSError, ValueError, TypeError) as exc:
            return {'error': str(exc)}
        finally:
            self.lock.release()
