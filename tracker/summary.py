"""Summary of an adventure, for the shareable image and to compare runs.

Read-only. Public values only: never the internal key of a Pokémon, which
contains its encryption constant.
"""
from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .profiles import PROFILES
from .progress import RunProgress
from .timeline import editable, events, parse_date

JSONDict = dict[str, Any]
MAX_FILE = 64 * 1024 * 1024


def _member(mon: JSONDict) -> JSONDict:
    level = mon.get('level')
    return {'species_id': mon['species_id'], 'species': str(mon.get('species') or '')[:40],
            'nickname': str(mon.get('nickname') or mon.get('species') or '')[:40],
            'level': level if type(level) is int and 1 <= level <= 100 else None}


def _is_mon(mon: Any) -> bool:
    return isinstance(mon, dict) and type(mon.get('species_id')) is int and mon['species_id'] > 0


def run_summary(progress: Any, party: Iterable[Any] | None, game: str) -> JSONDict:
    progress = progress if isinstance(progress, dict) else {}
    encounters = {k: v for k, v in (progress.get('encounters') or {}).items() if isinstance(v, dict)}
    origins = progress.get('origins') or {}
    dated = events(progress)
    block = editable(progress) or {}
    started = block.get('started_at')
    first = started or min((d for d in (block.get('since'), dated[0]['at'] if dated else None) if d),
                           key=lambda d: parse_date(d) or 0, default=None)
    deaths = [{**_member(e['pokemon']), 'route': str(e['pokemon'].get('met_location') or '')[:60],
               'at': e['recorded_at'] if parse_date(e.get('recorded_at')) else None}
              for e in (progress.get('deaths') or {}).values() if isinstance(e, dict) and _is_mon(e.get('pokemon'))]
    deaths.sort(key=lambda d: d['at'] or '')
    caps = progress.get('level_caps') or {}
    stage = next((s for s in caps.get('stages') or [] if s.get('id') == caps.get('current')), None) if caps.get('current') else None
    return {
        'game': game,
        # exact: the tracker saw the run begin; otherwise it is only the first record.
        'start': {'at': first, 'exact': started is not None}, 'last_at': dated[-1]['at'] if dated else None,
        'captures': len(encounters), 'deaths': deaths, 'missed': len(progress.get('missed_routes') or []),
        'routes': len({(v.get('origin_version'), v.get('met_location_id')) for k, v in encounters.items()
                       if origins.get(k, 'route') == 'route' and not v.get('egg')}),
        'stage': {'name': str(stage['name'])[:60], 'cap': stage['cap']} if stage else None,
        'team': [_member(m) for m in party or [] if _is_mon(m)][:6],
    }


def _read(path: Path) -> Any:
    try:
        if path.stat().st_size > MAX_FILE:
            return None
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError, RecursionError):
        return None


def stored_summaries(directory: Path, suffix_of: Any, skip: str | None = None) -> list[JSONDict]:
    """One summary per game with history in a run folder. Files are only read, never repaired."""
    state = _read(directory / 'state.json')
    state = state if isinstance(state, dict) else {}
    found = []
    for game in PROFILES:
        path = directory / f'state{suffix_of(game)}-progress.json'
        if game == skip or not path.is_file():
            continue
        try:
            progress = RunProgress.validated(_read(path))
            party = state.get('party') if state.get('game') == game else []
            summary = run_summary(progress, party if isinstance(party, list) else [], game)
        except (ValueError, TypeError, AttributeError, KeyError):
            continue  # Damaged: the run itself recovers it when it is opened.
        if summary['captures'] or summary['deaths']:
            found.append(summary)
    return found
