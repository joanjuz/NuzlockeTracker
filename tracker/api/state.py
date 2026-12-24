"""Estado de la partida, referencia, diagnóstico, procesos y WebSocket.

GET:  /api/session, /api/processes, /api/state, /api/templates, /api/analysis,
      /api/routes[?game=], /api/move/<id>, /api/learnset?species=&form=&level=[&game=], /api/diagnostic, /api/teams, /ws
POST: /api/diagnostic/save, /api/templates, /api/teams
"""
from __future__ import annotations

import base64
import hashlib
import json
import struct
from urllib.parse import parse_qs, urlsplit

from tracker import __version__
from tracker.process_memory import list_emulator_instances
from tracker.game_data import MAX_BYTES as GAME_DATA_LIMIT
from tracker.multigen.rom_data import UPLOAD_LIMIT as ROM_DATA_LIMIT
from tracker.virtual_teams import REQUEST_LIMIT as TEAMS_LIMIT

from .routing import exact, route

WS_GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'
TEMPLATES_LIMIT = 500000


def frame(payload, opcode=1):
    raw = payload.encode() if isinstance(payload, str) else payload
    size = len(raw)
    if size < 126:
        length = bytes([size])
    elif size < 65536:
        length = b'\x7e' + struct.pack('!H', size)
    else:
        length = b'\x7f' + struct.pack('!Q', size)
    return bytes([128 | opcode]) + length + raw


# --- GET ---------------------------------------------------------------------

def session(req, _match):
    ctx = req.ctx
    service = ctx.service
    req.reply(200, {'token': ctx.token, 'version': __version__, 'profile': ctx.profile,
                    'saved_connection': saved_connection(service)})


def saved_connection(service):
    """Game and mode for the form. The PID stays out: it belongs to one run of the emulator."""
    config = getattr(service, 'config', None)
    if not config or not service.snapshot().get('session_saved'):
        return None
    return {key: config[key] for key in ('game', 'mode', 'port') if key in config}


def processes(req, _match):
    try:
        found = [{'pid': p['pid'], 'name': p.get('name', ''),
                  'title': p.get('title', ''), 'game': p.get('game_hint'),
                  'creation_time': p.get('creation_id')}
                 for p in list_emulator_instances()]
        req.reply(200, {'processes': found})
    except (OSError, RuntimeError, ValueError) as exc:
        req.reply(200, {'processes': [], 'error': str(exc)})


def state(req, _match):
    req.reply(200, req.ctx.service.snapshot())


def templates_status(req, _match):
    req.reply(200, req.ctx.service.templates.status())


def analysis(req, _match):
    req.reply(200, {k: v for k, v in req.ctx.service.reference.analysis.items() if k != 'pokemon'})


def routes(req, _match):
    # ?game= lets the Companion view load the PARTNER's catalog.
    service = req.ctx.service
    requested = parse_qs(urlsplit(req.path).query).get('game', [None])[0]
    if isinstance(requested, str) and 0 < len(requested) <= 40:
        req.reply(200, service.reference.routes(requested))
    else:  # Only the local run may use the data of the local ROM.
        req.reply(200, service.reference.wild(req.ctx.fields('game')['game'], service.catalog))


def _rom_status(service, game):
    return {**service.rom_data.status(service.snapshot_fields('game')['game']), **service.rom_data.request(game)}


def rom_data_status(req, _match):
    game = parse_qs(urlsplit(req.path).query).get('game', [None])[0]
    req.reply(200, _rom_status(req.ctx.service, game))


def rom_data_action(req, match):
    service = req.ctx.service
    try:
        data = req.read_json(ROM_DATA_LIMIT, 'Los datos de la ROM son demasiado grandes', 'Solicitud inválida')
        if match[1] == 'load':
            service.load_rom_data(data.get('game'), data.get('code'), data.get('file'), data.get('parts'))
        else:
            service.remove_rom_data()
        req.reply(200, _rom_status(service, data.get('game')))
    except (ValueError, TypeError, UnicodeError) as exc:
        req.reply(400, {'error': str(exc)})
    except OSError:
        req.reply(500, {'error': 'No se pudieron guardar los datos de la ROM. Se conservan los anteriores.'})


def move(req, match):
    service = req.ctx.service
    try:
        suffix = match[1]
        if not suffix.isdigit():
            raise ValueError('ID inválido')
        req.reply(200, service.reference.move(int(suffix), service.catalog))
    except ValueError as exc:
        req.reply(404, {'error': str(exc)})


def learnset(req, _match):
    service = req.ctx.service
    query = {key: values[0] for key, values in parse_qs(urlsplit(req.path).query).items()}

    def number(name, low, high, optional=False):
        text = query.get(name, '')
        if optional and not text:
            return None
        if not (text.isascii() and text.isdigit() and len(text) <= 4 and low <= int(text) <= high):
            raise ValueError('Consulta de movimientos inválida')
        return int(text)
    try:
        # ?game= is the partner's game: the data of the local ROM does not describe it.
        partner = query.get('game')
        if partner is not None and len(partner) > 40:
            raise ValueError('Consulta de movimientos inválida')
        req.reply(200, service.reference.learnset(number('species', 1, 1025), number('form', 0, 255), number('level', 1, 100, optional=True),
                                                  partner or req.ctx.fields('game')['game'], service.catalog, local=partner is None))
    except ValueError as exc:
        req.reply(400, {'error': str(exc)})


def diagnostic(req, _match):
    ctx = req.ctx
    current = ctx.fields('connection', 'game')
    layout_error = getattr(getattr(ctx.profiles, 'layout', None), 'last_error', None)
    req.reply(200, {'connection': current['connection'], 'game': current['game'],
                    'details': ctx.service.diagnostic or {}, 'layout_error': layout_error})


def websocket(req, _match):
    if req.headers.get('Upgrade', '').lower() != 'websocket' or req.headers.get('Sec-WebSocket-Version') != '13':
        req.reply(400, {})
        return
    key = req.headers.get('Sec-WebSocket-Key', '')
    try:
        if len(base64.b64decode(key, validate=True)) != 16:
            raise ValueError()
    except ValueError:
        req.reply(400, {})
        return
    accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()
    req.send_response(101)
    req.send_header('Upgrade', 'websocket')
    req.send_header('Connection', 'Upgrade')
    req.send_header('Sec-WebSocket-Accept', accept)
    req.end_headers()
    service = req.ctx.service
    req.connection.settimeout(3)
    revision = -1
    try:
        while not service.stop.is_set():
            current = service.snapshot()
            if current['revision'] != revision:
                req.connection.sendall(frame(json.dumps(current, ensure_ascii=False)))
                revision = current['revision']
            with service.condition:
                service.condition.wait_for(
                    lambda: service.state['revision'] != revision or service.stop.is_set(), timeout=10)
            if req.ctx.current_revision() == revision:
                req.connection.sendall(frame(b'', 9))  # ping
    except OSError:
        pass
    req.close_connection = True


# --- POST --------------------------------------------------------------------

def save_diagnostic(req, _match):
    try:
        req.reply(200, {'ok': True, 'path': req.ctx.service.save_diagnostic()})
    except OSError as exc:
        req.reply(500, {'error': 'No se pudo guardar el archivo: ' + str(exc)})


def import_templates(req, _match):
    try:
        data = req.read_json(TEMPLATES_LIMIT, 'Plantilla demasiado grande', 'Plantillas inválidas')
        req.reply(200, req.ctx.service.import_templates(data.get('files')))
    except (ValueError, TypeError, UnicodeError, KeyError) as error:
        req.reply(400, {'error': str(error)})


def game_data_status(req, _match):
    service=req.ctx.service
    manager=getattr(service,'game_data',None)
    if manager is None:
        req.reply(200,{'loaded':False,'active':False,'error':'DGD está disponible en partidas locales, fuera de la demo.'})
        return
    req.reply(200,manager.status(service.snapshot_fields('game')['game']))


def game_data_action(req, match):
    service=req.ctx.service
    try:
        if getattr(service,'game_data',None) is None:
            raise ValueError('DGD está disponible en partidas locales, fuera de la demo.')
        data=req.read_json(GAME_DATA_LIMIT+100000,'Archivo DGD demasiado grande','Solicitud DGD inválida')
        action=match[1]
        if action=='preview':result=service.preview_game_data(data.get('content'),data.get('game'))
        elif action=='apply':result=service.apply_game_data(data.get('previewToken'),data.get('game'),data.get('acknowledgeUnknownRevision'))
        else:result=service.remove_game_data()
        req.reply(200,result)
    except (ValueError,TypeError,UnicodeError,KeyError) as exc:
        req.reply(400,{'error':str(exc)})
    except OSError:
        req.reply(500,{'error':'No se pudo guardar o retirar DGD. Se conserva la importación anterior.'})


def teams_status(req, _match):
    req.reply(200, req.ctx.service.virtual_teams.view())


def teams_action(req, _match):
    try:
        store = req.ctx.service.virtual_teams
        data = req.read_json(TEAMS_LIMIT, 'Solicitud demasiado grande', 'Solicitud de equipos inválida')
        if data.get('scope') != store.scope or req.ctx.service.virtual_teams is not store:
            req.reply(409, {'error': 'La partida o el juego cambió. Vuelve a abrir el asistente antes de guardar.'})
            return
        req.reply(200, store.apply(data))
    except (ValueError, TypeError, UnicodeError) as exc:
        req.reply(400, {'error': str(exc)})
    except OSError:
        req.reply(500, {'error': 'No se pudo guardar el equipo. Los equipos anteriores se conservan.'})


ROUTES_GET = [
    exact('/api/session', session),
    exact('/api/processes', processes),
    exact('/api/state', state),
    exact('/api/templates', templates_status),
    exact('/api/game-data', game_data_status),
    exact('/api/rom-data', rom_data_status),
    exact('/api/analysis', analysis),
    exact('/api/teams', teams_status),
    exact('/api/routes', routes),
    route(r'/api/move/(.*)', move),
    exact('/api/learnset', learnset),
    exact('/api/diagnostic', diagnostic),
    exact('/ws', websocket),
]

ROUTES_POST = [
    exact('/api/diagnostic/save', save_diagnostic),
    exact('/api/templates', import_templates),
    exact('/api/teams', teams_action),
    route(r'/api/game-data/(preview|apply|remove)', game_data_action),
    route(r'/api/rom-data/(load|remove)', rom_data_action),
]
