"""What each rival showed in earlier battles of this run and game.

Only Pokémon that came out and moves they used are kept, never what the rival still
hides. A later battle with the same Pokémon (species, form and level) finds them again.
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
MAX_BATTLES = 200
MAX_POKEMON = 12
MAX_MOVES = 12
MAX_BYTES = 1_000_000

Key = tuple[int, int, int]
Battle = dict[str, Any]


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _key(pokemon: dict[str, Any]) -> Key:
    return pokemon['species_id'], pokemon['form'], pokemon['level']


def _keys(battle: Battle) -> set[Key]:
    return {_key(pokemon) for pokemon in battle['pokemon']}


def _number(value: Any, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ValueError('Dato de combate inválido')
    return value


def _valid(battle: Any) -> Battle:
    if not isinstance(battle, dict) or not isinstance(battle.get('at'), str) or not isinstance(battle.get('pokemon'), list):
        raise ValueError('Combate inválido')
    pokemon = [{'species_id': _number(p.get('species_id'), 1, 2000), 'form': _number(p.get('form'), 0, 255),
                'level': _number(p.get('level'), 1, 100), 'moves': [_number(m, 1, 2000) for m in p['moves'][:MAX_MOVES]]}
               for p in battle['pokemon'][:MAX_POKEMON]]
    if not pokemon:
        raise ValueError('Combate vacío')
    return {'at': datetime.fromisoformat(battle['at']).isoformat(), 'times': _number(battle.get('times'), 1, 9999), 'pokemon': pokemon}


def _same_rival(one: Battle, other: Battle) -> bool:
    """The same team, or a longer battle with it. A single Pokémon in common is not enough."""
    a, b = _keys(one), _keys(other)
    return a == b or min(len(a), len(b)) > 1 and (a <= b or b <= a)


def _merged(old: Battle, new: Battle) -> Battle:
    pokemon = {_key(p): {**p, 'moves': list(p['moves'])} for p in old['pokemon']}
    for p in new['pokemon']:
        known = pokemon.setdefault(_key(p), {**p, 'moves': []})
        known['moves'] = list(dict.fromkeys([*known['moves'], *p['moves']]))[:MAX_MOVES]
    return {'at': new['at'], 'times': old['times'] + new['times'], 'pokemon': list(pokemon.values())[:MAX_POKEMON]}


class RivalNotes:
    """JSON file with the battles of one run and game, newest last."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)
        self.lock = threading.Lock()
        self.battles: list[Battle] = []
        self.current: tuple[int, Battle] | None = None
        self.read_only = False
        self._load()

    def _load(self) -> None:
        try:
            if not self.path.is_file():
                return
            if self.path.stat().st_size > MAX_BYTES:
                raise ValueError('Archivo demasiado grande')
            data = json.loads(self.path.read_text(encoding='utf-8'))
            if type(data.get('schema_version')) is not int:
                raise ValueError('Formato desconocido')
            if data['schema_version'] > SCHEMA_VERSION:
                self.read_only = True  # Written by a later version: kept untouched.
                return
            self.battles = [_valid(battle) for battle in data['battles'][-MAX_BATTLES:]]
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            self.battles = []
            try:
                os.replace(self.path, self.path.with_name(self.path.name + '.corrupt'))
            except OSError:
                self.read_only = True

    @staticmethod
    def _joined(battles: list[Battle], battle: Battle) -> list[Battle]:
        for index in range(len(battles) - 1, -1, -1):
            if _same_rival(battles[index], battle):
                return [*battles[:index], *battles[index + 1:], _merged(battles[index], battle)]
        return [*battles, battle][-MAX_BATTLES:]

    def observe(self, view: dict[str, Any] | None) -> Battle | None:
        """Note what the battle in progress shows; return an earlier battle with the same rival."""
        if view is None:
            return None
        with self.lock:
            shown = [{**{key: p[key] for key in ('species_id', 'form', 'level')}, 'moves': [m['id'] for m in p['moves']][:MAX_MOVES]}
                     for p in (*view['rival'], *view['others'])][:MAX_POKEMON]
            if self.current is not None and self.current[0] != view['number']:
                self._finish()
            if shown:
                before = self.current[1] if self.current else None
                if before is None or before['pokemon'] != shown:
                    self.current = view['number'], {'at': before['at'] if before else _now(), 'times': 1, 'pokemon': shown}
                    self._write()
            return self._earlier()

    def _finish(self) -> None:
        if self.current is not None:
            self.battles = self._joined(self.battles, self.current[1])
            self.current = None

    def close(self) -> None:
        """Another run or game opens: the battle in progress belongs to this one."""
        with self.lock:
            self._finish()

    def _earlier(self) -> Battle | None:
        if self.current is None:
            return None
        shown = _keys(self.current[1])
        found = next((battle for battle in reversed(self.battles) if shown <= _keys(battle)), None)
        return json.loads(json.dumps(found)) if found else None

    def _write(self) -> None:
        if self.read_only or self.current is None:
            return
        # A battle without a used move says nothing useful for the next one.
        if not any(p['moves'] for p in self.current[1]['pokemon']) and len(self.current[1]['pokemon']) < 2:
            return
        content = {'schema_version': SCHEMA_VERSION, 'battles': self._joined(self.battles, self.current[1])}
        temporary = self.path.with_name(self.path.name + '.tmp')
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_text(json.dumps(content, ensure_ascii=False), encoding='utf-8')
            os.replace(temporary, self.path)
        except OSError:
            pass  # Still remembered while the tracker is open; written again with the next move.
