"""Copias de seguridad de las partidas (GET/POST /api/backups).

Como en profiles.py, sin LocalBackend (server.py o pruebas) responden 404.
"""
from __future__ import annotations

from .routing import exact

BACKUPS_LIMIT = 1024


def status(req, _match):
    if req.ctx.profiles is None:
        req.reply(404, {'error': 'Copias no disponibles'})
        return
    try:
        req.reply(200, req.ctx.profiles.backups_status())
    except OSError:
        req.reply(500, {'error': 'No se pudo leer la carpeta de copias.'})


def change(req, _match):
    backend = req.ctx.profiles
    if backend is None:
        req.reply(404, {'error': 'Copias no disponibles'})
        return
    try:
        obj = req.read_json(BACKUPS_LIMIT, 'Solicitud demasiado grande', 'Solicitud incorrecta')
        action = obj.get('action')
        if action == 'create':
            result = backend.create_backup()
        elif action == 'restore':
            result = backend.restore_backup(obj.get('run'), obj.get('copy'))
        else:
            raise ValueError('Acción de copia inválida')
        req.reply(200, result)
    except OSError:
        req.reply(400, {'error': 'No se pudo escribir en el disco. Comprueba el espacio libre.'})
    except (ValueError, TypeError, RuntimeError) as exc:
        req.reply(400, {'error': str(exc)})


ROUTES_GET = [exact('/api/backups', status)]
ROUTES_POST = [exact('/api/backups', change)]
