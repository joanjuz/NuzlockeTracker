"""Resumen de las aventuras guardadas (GET /api/summary). Solo lectura y solo local."""
from __future__ import annotations

from ..service import TrackerService
from ..summary import run_summary, stored_summaries
from .routing import exact


def summaries(req, _match):
    ctx = req.ctx
    state = ctx.fields('progress', 'party', 'game')
    store = ctx.profiles.profiles if ctx.profiles is not None else None
    runs = store.profiles() if store is not None else [{'id': ctx.profile, 'name': 'Partida abierta'}]
    names = {run['id']: run['name'] for run in runs}
    result = [{'id': f"{ctx.profile}|{state['game']}", 'name': names.get(ctx.profile, 'Partida abierta'),
               **run_summary(state.get('progress'), state.get('party'), state['game'])}]
    for run in runs if store is not None else ():
        active = run['id'] == ctx.profile
        try:
            found = stored_summaries(store.directory(run['id']), TrackerService.progress_suffix,
                                     skip=state['game'] if active else None)
        except (OSError, ValueError):
            continue
        result += [{'id': f"{run['id']}|{item['game']}", 'name': run['name'], **item} for item in found]
    req.reply(200, {'runs': result})


ROUTES_GET = [exact('/api/summary', summaries)]
