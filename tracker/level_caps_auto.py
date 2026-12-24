"""Automatic change of the manual level-cap stage, from the levels of the team.

When two or more Pokémon of the team are above the cap of the current stage in
two readings in a row, the run has moved on: the stage advances by itself. One
Pokémon alone only gets a suggestion, because it may simply be over-levelled.

Kept apart from the stage list on purpose: the ``level_caps`` block inside the
progress file is not changed in shape, so earlier versions of the tracker keep
reading it. This module stores its switch per run and game in its own small
file. It never reads or writes game memory.
"""
from __future__ import annotations

import json
import os
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

JSONDict = dict[str, Any]

FORMAT = 'progressive-tracker-level-caps-auto'
VERSION = 1
MAX_BYTES = 4096
# A level-up must be seen again in the next reading, and soon, before it counts.
CONFIRM_SECONDS = 30.0
# One over-levelled Pokémon does not mean that the stage is over.
TEAM_OVER_CAP = 2


def _key(p: Any) -> str | None:
    ec = p.get('encryption_constant')
    return f"{p.get('origin_version', 33)}:{ec}" if type(ec) is int else None


def party_levels(party: Any) -> dict[str, JSONDict]:
    """Valid, hatched party members of a reading, by specimen key."""
    result: dict[str, JSONDict] = {}
    for p in party if isinstance(party, list) else []:
        if not isinstance(p, dict) or p.get('egg') or p.get('checksum_valid') is not True:
            continue
        key, level = _key(p), p.get('level')
        if key is None or type(level) is not int or not 1 <= level <= 100:
            continue
        result[key] = {'level': level, 'name': str(p.get('nickname') or p.get('species') or 'Pokémon')[:40]}
    return result


class LevelUpWatcher:
    """Finds confirmed level increases across the cap between recent live readings.

    A level-up counts only when the same specimen was in the party in the
    previous live reading with a level at or below the cap, is now above it,
    and the next reading confirms it. Loading a team that is already above the
    cap, swapping party members, reconnecting or changing game never counts:
    the first reading after any interruption only sets the baseline.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock
        self.previous: dict[str, JSONDict] | None = None
        self.pending: JSONDict | None = None
        self.previous_at: float | None = None

    def reset(self) -> None:
        self.previous = None
        self.pending = None
        self.previous_at = None

    def observe(self, party: Any, cap: int | None) -> JSONDict | None:
        """Feed one live reading. Returns ``{'key','name','from','to','cap'}`` once a crossing is confirmed."""
        current = party_levels(party)
        now_at = self.clock()
        previous_at, self.previous_at = self.previous_at, now_at
        previous, self.previous = self.previous, current
        pending, self.pending = self.pending, None
        if (previous is None or cap is None or previous_at is None
                or now_at - previous_at > CONFIRM_SECONDS):
            return None
        # Check the whole team before confirming a previously observed crossing.
        if set(current) != set(previous) or any(current[key]['level'] < previous[key]['level'] for key in current):
            return None
        if pending is not None:
            now = current.get(pending['key'])
            # Confirmed: same specimen, same cap, still above it, read again in time.
            if (now is not None and pending['cap'] == cap and now['level'] >= pending['to']
                    and now_at - pending['seen'] <= CONFIRM_SECONDS):
                return {k: pending[k] for k in ('key', 'name', 'from', 'to', 'cap')}
        for key, now in current.items():
            before = previous.get(key)
            if before is not None and before['level'] <= cap < now['level']:
                self.pending = {'key': key, 'name': now['name'], 'from': before['level'], 'to': now['level'],
                                'cap': cap, 'seen': now_at}
                # Keep the pre-level-up baseline so the confirmation compares the same crossing.
                self.previous = {**current, key: before}
                break
        return None


class LevelCapsAuto:
    """The per-run, per-game switch (on unless turned off) and the last automatic event of this session."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)
        self.enabled = not self.path.exists()  # A damaged or newer file leaves it off.
        self.read_only = False
        # Stage chosen by hand while part of the team was already above its cap: those do not count.
        self.held: tuple[str, frozenset[str]] | None = None
        self.over: tuple[str, frozenset[str], float] | None = None
        self.event: JSONDict | None = None
        self.watcher = LevelUpWatcher()
        try:
            if self.path.is_file() and self.path.stat().st_size <= MAX_BYTES:
                data = json.loads(self.path.read_text(encoding='utf-8'))
                if isinstance(data, dict) and data.get('format') == FORMAT and type(data.get('version')) is int:
                    if data['version'] > VERSION:
                        # Written by a newer tracker: left untouched and off here.
                        self.read_only = True
                    elif type(data.get('enabled')) is bool:
                        self.enabled = data['enabled']
                        self.held = self._saved_hold(data.get('held'))
        except (OSError, ValueError):
            pass

    @staticmethod
    def _saved_hold(block: Any) -> tuple[str, frozenset[str]] | None:
        if not isinstance(block, dict) or not isinstance(block.get('stage'), str) or not isinstance(block.get('pokemon'), list):
            return None
        return block['stage'], frozenset(k for k in block['pokemon'][:6] if isinstance(k, str))

    def reset(self) -> None:
        """Start again from the next reading (reconnection, another game, imported data...)."""
        self.watcher.reset()
        self.over = None

    def check_writable(self) -> None:
        if self.read_only:
            raise ValueError('El avance automático de esta partida lo configuró una versión más nueva del tracker; '
                             'no se modifica aquí.')

    def set_enabled(self, enabled: Any) -> bool:
        if type(enabled) is not bool:
            raise ValueError('Indica si el avance automático se activa o se desactiva.')
        self.check_writable()
        if enabled == self.enabled:
            return False
        self._save(enabled, None)
        self.enabled, self.held = enabled, None
        self.reset()
        self.event = None
        return True

    def _save(self, enabled: bool, held: tuple[str, frozenset[str]] | None) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(self.path.name + '.tmp')
        document: JSONDict = {'format': FORMAT, 'version': VERSION, 'enabled': enabled,
                              'updated_at': datetime.now(timezone.utc).isoformat()}
        if held is not None:
            document['held'] = {'stage': held[0], 'pokemon': sorted(held[1])}
        temporary.write_text(json.dumps(document), encoding='utf-8')
        os.replace(temporary, self.path)

    def chosen_by_hand(self, party: Any, caps: JSONDict) -> None:
        """The player's choice wins: the members already above that cap never move it again.

        It advances by itself once another Pokémon goes above the cap.
        """
        self.reset()
        self.event = None
        cap = caps.get('current_cap')
        above = frozenset(k for k, p in party_levels(party).items() if cap is not None and p['level'] > cap)
        held = (caps['current'], above) if above else None
        if held == self.held or self.read_only:
            return
        self.held = held
        try:
            self._save(self.enabled, held)
        except OSError:
            pass  # Still respected while the tracker is open.

    def view(self) -> JSONDict:
        return {'enabled': self.enabled, 'read_only': self.read_only,
                'event': None if self.event is None else dict(self.event)}

    def _advance(self, party: Any, caps: JSONDict) -> JSONDict | None:
        """The stage that fits the team, when two readings in a row show it above the current cap."""
        stages, index = caps['stages'], caps['current_index']
        current, members, now = stages[index], party_levels(party), self.watcher.clock()
        above = frozenset(k for k, p in members.items() if p['level'] > current['cap'])
        previous, self.over = self.over, (current['id'], above, now)
        if previous is None or previous[0] != current['id'] or now - previous[2] > CONFIRM_SECONDS:
            return None
        above &= previous[1]
        if len(above) < TEAM_OVER_CAP:
            return None
        if self.held is not None and self.held[0] == current['id'] and above <= self.held[1]:
            return None
        target = index
        # A lower cap next is left to the player: the list does not follow the levels there.
        while (target + 1 < len(stages) and stages[target + 1]['cap'] >= stages[target]['cap']
               and sum(members[k]['level'] > stages[target]['cap'] for k in above) >= TEAM_OVER_CAP):
            target += 1
        if target == index:
            return None
        self.over = None
        return {**self._event('advance', current, stages[target]),
                'members': [dict(members[k]) for k in members if k in above]}

    @staticmethod
    def _event(kind: str, current: JSONDict, following: JSONDict) -> JSONDict:
        return {'id': secrets.token_hex(6), 'kind': kind, 'at': datetime.now(timezone.utc).isoformat(),
                'from_stage': {'id': current['id'], 'name': current['name'], 'cap': current['cap']},
                'to_stage': {'id': following['id'], 'name': following['name'], 'cap': following['cap']}}

    def decide(self, party: Any, caps: JSONDict) -> JSONDict | None:
        """One live reading plus the current caps view -> an event to apply, or None.

        ``advance`` is applied by the service and can be undone; ``suggest``
        (one Pokémon above the cap, or a lower cap next) waits for the player.
        """
        usable = self.enabled and caps.get('status') == 'ok' and caps.get('current_index') is not None
        crossing = self.watcher.observe(party, caps.get('current_cap') if usable else None)
        if not usable:
            self.over = None
            return None
        advance = self._advance(party, caps)
        if advance is not None:
            return advance
        stages, index = caps['stages'], caps['current_index']
        if crossing is None or index + 1 >= len(stages):
            return None
        current, following = stages[index], stages[index + 1]
        return {**self._event('suggest', current, following),
                'reason': 'decreasing_cap' if following['cap'] < current['cap'] else 'one_above',
                'pokemon': crossing['name'], 'from_level': crossing['from'], 'to_level': crossing['to']}
