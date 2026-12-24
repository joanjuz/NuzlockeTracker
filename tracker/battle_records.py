"""Battle record of one Pokémon, as each generation leaves it in memory. Pure decoding, no reading.

A record that is not fully consistent gives None: the memory of a finished battle
is reused by the game and must never be shown as a rival.

Checked against real battles: Generation 4 (Platinum), Generation 5 (White 2) and
the player's side of Generation 7 (Ultra Moon).
"""
from __future__ import annotations

import struct
from typing import Any

from .game_data import TYPE_NAMES

Record = dict[str, Any]

STAGES_5 = ('ATQ', 'DEF', 'ATE', 'DEE', 'VEL', 'PRE', 'EVA')
STAGES_4 = ('ATQ', 'DEF', 'VEL', 'ATE', 'DEE', 'PRE', 'EVA')
# Before Generation 5 there is a «???» type between Steel and Fire.
TYPES_4 = (*TYPE_NAMES[:9], None, *TYPE_NAMES[9:17])
MAX_PP = 64

GEN4_LENGTH = 0xC0
GEN4_IDENTITY = 0x68
GEN5_LENGTH = 0x104 + 4 * 14
GEN6_LENGTH = 0x10A + 4 * 14
GEN7_LENGTH = 0x1F0 + 4 * 14


def _moves(raw: bytes, offset: int, highest: int) -> list[tuple[int, int, int | None]] | None:
    """Four slots of 14 bytes that start with move, PP and maximum PP."""
    found: list[tuple[int, int, int | None]] = []
    for slot in range(4):
        move, pp, maximum = struct.unpack_from('<HBB', raw, offset + 14 * slot)
        if not move:
            if any(struct.unpack_from('<HBB', raw, offset + 14 * later)[0] for later in range(slot, 4)):
                return None
            break
        if move > highest or not 0 < maximum <= MAX_PP or pp > maximum:
            return None
        found.append((move, pp, maximum))
    return found or None


def _types(indexes: bytes, names: tuple[str | None, ...] | list[str]) -> list[str] | None:
    if any(index >= len(names) for index in indexes):
        return None
    return [name for name in dict.fromkeys(names[index] for index in indexes) if name]


def _stages(values: bytes, names: tuple[str, ...]) -> dict[str, int] | None:
    if any(value > 12 for value in values):
        return None
    return {name: value - 6 for name, value in zip(names, values) if value != 6}


def _record(species: int, highest: int, level: int, hp: int, maximum: int, ability: int, types: list[str] | None,
            moves: list[tuple[int, int, int | None]] | None, stages: dict[str, int] | None, form: int = 0) -> Record | None:
    if not 0 < species <= highest or not 1 <= level <= 100 or not 0 < maximum <= 999 or hp > maximum:
        return None
    if types is None or moves is None or stages is None:
        return None
    return {'species_id': species, 'form': form, 'level': level, 'hp': hp, 'max_hp': maximum, 'ability_id': ability,
            'types': types, 'moves': moves, 'stages': stages}


def decode_gen4(raw: bytes) -> Record | None:
    """One of the four places of the field. It has no maximum PP."""
    species = struct.unpack_from('<H', raw)[0]
    moves: list[tuple[int, int, int | None]] | None = []
    for move, pp in zip(struct.unpack_from('<4H', raw, 0x0C), raw[0x2C:0x30]):
        if move > 467 or pp > MAX_PP or not move and pp:
            return None
        if move:
            moves.append((move, pp, None))
    hp, maximum = struct.unpack_from('<iI', raw, 0x4C)
    if hp < 0:
        return None
    found = _record(species, 493, raw[0x34], hp, maximum, raw[0x27], _types(raw[0x24:0x26], TYPES_4), moves or None,
                    _stages(raw[0x19:0x20], STAGES_4), raw[0x26] & 31)
    if found is not None:
        # Status flag of Transform: the record is a copy of the other Pokémon.
        found['transformed'] = bool(struct.unpack_from('<I', raw, 0x70)[0] & 1 << 21)
    return found


def decode_gen5(raw: bytes) -> Record | None:
    species, maximum, hp = struct.unpack_from('<3H', raw, 0x0C)
    return _record(species, 649, raw[0x18], hp, maximum, raw[0x1A], _types(raw[0xF8:0xFA], TYPE_NAMES[:17]),
                   _moves(raw, 0x104, 559), _stages(raw[0xFC:0x103], STAGES_5))


def decode_3ds(raw: bytes, generation: int) -> Record | None:
    """X/Y, ORAS and Ultra Sun/Ultra Moon: same beginning, the rest at another distance."""
    types_at, moves_at = (0xF4, 0x10A) if generation == 6 else (0x1D8, 0x1F0)
    species, maximum, hp = struct.unpack_from('<3H', raw)
    return _record(species, 721 if generation == 6 else 807, raw[12], hp, maximum, struct.unpack_from('<H', raw, 10)[0],
                   _types(raw[types_at:types_at + 2], TYPE_NAMES), _moves(raw, moves_at, 621 if generation == 6 else 728), {})
