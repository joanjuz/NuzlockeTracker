"""Dates of one run: when it started, each capture and each stage change.

Stored inside the run history. Deaths already carry their own date. Pokémon
that were in the game before the tracker saw it have no date: it is never
guessed, only left out.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from datetime import datetime, timezone
from typing import Any

JSONDict = dict[str, Any]
VERSION = 1
MAX_CAPTURES = 1200
MAX_STAGE_LOG = 300
_KEY = re.compile(r'[0-9]{1,3}:[0-9]{1,10}')


def now_text() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_date(value: Any) -> datetime | None:
    if not isinstance(value, str) or len(value) > 40:
        return None
    try:
        date = datetime.fromisoformat(value)
        return date if date.tzinfo is not None else date.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def validated_timeline(block: Any) -> JSONDict | None:
    """Clean copy, or None when damaged: dates never put the rest at risk."""
    if not isinstance(block, dict):
        return None
    if type(block.get('version')) is int and block['version'] > VERSION:
        return block  # Written by a newer tracker: kept untouched.
    captures, boxes, stages = block.get('captures'), block.get('known_boxes'), block.get('stages')
    if parse_date(block.get('since')) is None or not isinstance(captures, dict) or not isinstance(boxes, list) or not isinstance(stages, list):
        return None
    started = block.get('started_at')
    return {
        'version': VERSION, 'since': block['since'], 'started_at': started if parse_date(started) else None,
        'captures': {k: v for k, v in list(captures.items())[:MAX_CAPTURES] if isinstance(k, str) and _KEY.fullmatch(k) and parse_date(v)},
        'known_boxes': sorted({b for b in boxes if type(b) is int and 1 <= b <= 40}),
        'stages': [{'at': s['at'], 'name': s['name'][:60], 'cap': s['cap']} for s in stages[-MAX_STAGE_LOG:]
                   if isinstance(s, dict) and parse_date(s.get('at')) and isinstance(s.get('name'), str) and type(s.get('cap')) is int],
    }


def editable(data: JSONDict) -> JSONDict | None:
    block = data.get('timeline')
    return block if isinstance(block, dict) and block.get('version') == VERSION else None


def note_reading(data: JSONDict, party: Iterable[str], boxes: Mapping[int, list[str]], known: set[str], empty: bool,
                 now: str | None = None) -> bool:
    """Date the Pokémon that appeared in this reading.

    ``known`` holds the keys seen before it and ``empty`` tells whether the run
    had no history at all. A box read for the first time only shows what was
    already there; so does the first reading of a run that is under way.
    """
    now = now or now_text()
    party = list(party)
    block = data.get('timeline')
    if block is None:
        total = len(party) + sum(map(len, boxes.values()))
        if not total:
            return False
        beginning = empty and total == 1  # Only the starter: the run begins here.
        data['timeline'] = {'version': VERSION, 'since': now, 'started_at': now if beginning else None,
                            'captures': {party[0]: now} if beginning and party else {},
                            'known_boxes': sorted(boxes), 'stages': []}
        return True
    if block.get('version') != VERSION:
        return False
    seen = set(block['known_boxes'])
    fresh = [k for k in party if k not in known]
    fresh += [k for number, keys in boxes.items() if number in seen for k in keys if k not in known]
    before = {k for number, keys in boxes.items() if number not in seen for k in keys}
    changed = False
    for key in dict.fromkeys(fresh):
        if key not in before and key not in block['captures'] and len(block['captures']) < MAX_CAPTURES:
            block['captures'][key] = now
            changed = True
    if set(boxes) - seen:
        block['known_boxes'] = sorted(seen | set(boxes))
        changed = True
    return changed


def note_stage(data: JSONDict, stage: Mapping[str, Any] | None) -> None:
    """Remember a change of stage; saved together with the change itself."""
    if stage is None:
        return
    if 'timeline' not in data:
        data['timeline'] = {'version': VERSION, 'since': now_text(), 'started_at': None, 'captures': {}, 'known_boxes': [], 'stages': []}
    block = editable(data)
    if block is not None:
        block['stages'] = [*block['stages'], {'at': now_text(), 'name': stage['name'], 'cap': stage['cap']}][-MAX_STAGE_LOG:]


def events(progress: Any, limit: int = 0) -> list[JSONDict]:
    """Captures, deaths and stages with a date, oldest first."""
    progress = progress if isinstance(progress, dict) else {}
    block = editable(progress) or {'captures': {}, 'stages': []}
    encounters = progress.get('encounters') or {}
    found = [{'kind': 'capture', 'at': at, 'key': key, 'pokemon': encounters[key]}
             for key, at in block['captures'].items() if isinstance(encounters.get(key), dict)]
    found += [{'kind': 'death', 'at': entry['recorded_at'], 'key': str(key), 'pokemon': entry['pokemon']}
              for key, entry in (progress.get('deaths') or {}).items()
              if isinstance(entry, dict) and isinstance(entry.get('pokemon'), dict) and parse_date(entry.get('recorded_at'))]
    found += [{'kind': 'stage', 'at': s['at'], 'key': '', 'stage': {'name': s['name'], 'cap': s['cap']}} for s in block['stages']]
    found.sort(key=lambda e: parse_date(e['at']) or datetime.min.replace(tzinfo=timezone.utc))
    return found[-limit:] if limit else found
