"""What has been seen of the current battle: who is fighting and the moves each one has used.

The game keeps the PP of every Pokémon in battle. When they go down, that move has
been used. Only used moves are published: what the rival still hides stays hidden.
"""
from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

SIDES = ('mine', 'rival')
# One unreadable tick is common while the game changes screen.
MISSES_TO_END = 5
# After a longer silence (the emulator was closed) the next reading is another battle.
SILENCE = 30.0
LOG_LIMIT = 80


class BattleLog:
    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self.clock = clock
        self.number = 0  # Never repeated while the tracker is open.
        self.reset()

    def reset(self) -> None:
        """Forget everything (another run, another game)."""
        self.open = False
        self.misses = 0
        self.last = 0.0
        self._clear()

    def _clear(self) -> None:
        self.seen: dict[str, dict[Any, dict[str, Any]]] = {side: {} for side in SIDES}
        self.active: dict[str, list[Any]] = {side: [] for side in SIDES}
        self.log: list[dict[str, Any]] = []
        self.uses = 0
        self.verified = True

    def update(self, sample: dict[str, Any] | None) -> None:
        """``sample``: {'verified', 'mine': [record], 'rival': [record]} or None outside a battle."""
        if sample is None:
            self.misses += 1
            if self.misses >= MISSES_TO_END:
                self.open = False
            return
        self.misses = 0
        now = self.clock()
        if not self.open or now - self.last > SILENCE:
            self._clear()
            self.open = True
            self.number += 1
        self.last = now
        self.verified = sample.get('verified', True)
        for side in SIDES:
            self._side(side, sample[side])

    def _side(self, side: str, records: list[dict[str, Any]]) -> None:
        seen = self.seen[side]
        movers, fighting = [], []
        for place, record in enumerate(records):
            key = record['key']
            if record.get('transformed') and place < len(self.active[side]):
                key = self.active[side][place]  # The copy also takes the identity of the other Pokémon.
            entry = seen.get(key)
            first = entry is None
            if entry is None:
                entry = seen[key] = {'key': key, 'used': {}, 'pp': {}, 'shown': False}
            for slot, (move, pp, maximum) in enumerate(record['moves']):
                before = entry['pp'].get(slot)
                if first and side == 'rival' and maximum is not None and pp < maximum:
                    entry['used'].setdefault(move, 0)  # Used before the tracker was watching.
                elif before is not None and before[0] == move and pp < before[1]:
                    entry['used'][move] = entry['used'].get(move, 0) + 1
                    movers.append(key)
                    self._note(side, key, record, move)
            entry['pp'] = {slot: (move, pp) for slot, (move, pp, _) in enumerate(record['moves'])}
            entry.update(record={**record, 'key': key})
            if record.get('active'):
                fighting.append(key)
            if record.get('active') or entry['used']:
                entry['shown'] = True
        # Without a known place in the field, the last one to use a move is the one fighting.
        if fighting or movers:
            self.active[side] = fighting or movers[-1:]

    def _note(self, side: str, key: Any, record: dict[str, Any], move: int) -> None:
        self.uses += 1
        self.log.append({'number': self.uses, 'side': side, 'species_id': record['species_id'], 'move': move,
                         'at': round(self.clock())})
        del self.log[:-LOG_LIMIT]

    def view(self) -> dict[str, Any] | None:
        """Safe to show: a rival's ability, exact HP and unused moves never leave this module."""
        if not any(self.seen.values()):
            return None
        return {'number': self.number, 'open': self.open, 'verified': self.verified, 'log': [dict(line) for line in self.log],
                'mine': [self._mine(self.seen['mine'][key]) for key in self.active['mine']],
                'rival': [self._rival(self.seen['rival'][key]) for key in self.active['rival']],
                'others': [self._rival(entry) for key, entry in self.seen['rival'].items()
                           if entry['shown'] and key not in self.active['rival']]}

    @staticmethod
    def _common(entry: dict[str, Any]) -> dict[str, Any]:
        record = entry['record']
        return {**{key: record[key] for key in ('species_id', 'form', 'level', 'types')}, 'stages': dict(record['stages'])}

    def _mine(self, entry: dict[str, Any]) -> dict[str, Any]:
        record = entry['record']
        return {**self._common(entry), 'identity': record.get('identity'), 'hp': record['hp'], 'max_hp': record['max_hp'],
                'moves': [{'id': move, 'pp': pp, 'uses': entry['used'].get(move, 0)} for move, pp, _ in record['moves']]}

    def _rival(self, entry: dict[str, Any]) -> dict[str, Any]:
        record = entry['record']
        # The game only draws a bar: whole percentages, and never 0 % while it is standing.
        percent = 0 if not record['hp'] else max(1, round(100 * record['hp'] / record['max_hp']))
        return {**self._common(entry), 'hp_percent': percent,
                'moves': [{'id': move, 'uses': uses} for move, uses in entry['used'].items()]}
