"""GET /api/update: aviso de nueva versión (solo local, nunca por la VPN).

POST /api/update: descargar o instalar esa versión, siempre a petición del usuario.

``ctx.updates`` es un tracker.updates.UpdateChecker; sin él (demo, pruebas)
se responde la versión actual sin comprobar nada.
"""
from __future__ import annotations

from tracker.updates import empty_status

from .routing import exact


def update_status(req, _match):
    backend = req.ctx.profiles
    if hasattr(backend, 'update_status'):
        req.reply(200, backend.update_status())
        return
    checker = req.ctx.updates
    req.reply(200, checker.status() if checker is not None else empty_status())


def update_action(req, _match):
    backend = req.ctx.profiles
    if not hasattr(backend, 'install_update'):
        req.reply(404, {'error': 'Actualización no disponible'})
        return
    try:
        action = req.read_json(1024, 'Solicitud demasiado grande', 'Solicitud incorrecta').get('action')
        if action == 'download':
            req.reply(200, backend.download_update())
        elif action == 'install':
            req.reply(200, backend.install_update())
        else:
            raise ValueError('Acción inválida')
    except (ValueError, TypeError) as exc:
        req.reply(400, {'error': str(exc)})
    except OSError:
        req.reply(500, {'error': 'No se pudo actualizar. Sigues con la versión actual.'})


ROUTES_GET = [exact('/api/update', update_status)]
ROUTES_POST = [exact('/api/update', update_action)]
