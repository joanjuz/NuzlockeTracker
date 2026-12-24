"""Both sides of a 3DS battle, read-only.

The player's records are at the places already used for the battle HP. The rivals'
come from public trackers (Citra-Tracker) and have not been checked with a game of
our own yet, so nothing is shown unless:

* the moves decoded from the player's own records are the ones in their party, which
  proves the layout for that game and version, and
* every rival record is consistent, read twice with the same result.
"""
from __future__ import annotations

import struct
from typing import Any

from .battle import BATTLE_START
from .battle_records import GEN6_LENGTH, GEN7_LENGTH, Record, decode_3ds

GEN7_STRIDE, GEN6_STRIDE = 816, 580
GEN7_RIVALS = 12          # 6 of the player, 6 of an ally, then the rivals
GEN6_FROM_STATS = 268     # start of the record, before the reference used for the HP
# Species on the other side of the field.
OPPONENT_USUM = 0x33F40D70
OPPONENT_XY = 138545352
OPPONENT_ORAS = 0x08CF727C - 0x0AF2F5C + 0x22EA60


def _twice(reader: Any, address: int, length: int) -> bytes | None:
    data = reader.read(address, length)
    return data if data == reader.read(address, length) else None


def _records(reader: Any, start: int, stride: int, count: int, generation: int) -> list[Record | None]:
    length = GEN6_LENGTH if generation == 6 else GEN7_LENGTH
    data = _twice(reader, start, stride * (count - 1) + length)
    if data is None:
        return []
    return [decode_3ds(data[at:at + length], generation) for at in range(0, stride * count, stride)]


def read_3ds_battle(reader: Any, party: list[dict[str, Any] | None], game: str, stats: int | None = None) -> dict[str, Any] | None:
    """``party`` was already matched with the battle; ``stats`` is where Generation 6 confirmed its HP."""
    if reader is None:
        return None
    team = [member for member in party if member]
    if game in ('Ultra Moon 1.0', 'Ultra Sun 1.0'):
        generation, start, stride, first, opponent = 7, BATTLE_START, GEN7_STRIDE, GEN7_RIVALS, OPPONENT_USUM
    elif stats is not None:
        generation, start, stride, first = 6, stats - GEN6_FROM_STATS, GEN6_STRIDE, len(team)
        opponent = OPPONENT_XY if game in ('Pokémon X 1.0', 'Pokémon Y 1.0') else OPPONENT_ORAS
    else:
        return None
    try:
        own = _records(reader, start, stride, len(team), generation)
        if len(own) != len(team) or None in own:
            return None
        mine = [record for record in own if record is not None]
        if not any([move for move, _, _ in record['moves']] == [move for move in member['moves'] if move]
                   for record, member in zip(mine, team)):
            return None
        rivals: list[Record] = []
        for record in _records(reader, start + first * stride, stride, 6, generation):
            if record is None:
                break
            rivals.append(record)
        if not rivals:
            return None
        species = struct.unpack('<H', _twice(reader, opponent, 2) or b'\0\0')[0]
    except (OSError, ConnectionError, ValueError, struct.error):
        return None
    for record, member in zip(mine, team):
        record.update(key=member['encryption_constant'], identity=member['encryption_constant'], active=False)
    for place, record in enumerate(rivals):
        record.update(key=place, active=False)
    facing = [record for record in rivals if record['species_id'] == species]
    if facing:
        next((record for record in facing if record['hp']), facing[0])['active'] = True
    return {'verified': False, 'mine': mine, 'rival': rivals}
