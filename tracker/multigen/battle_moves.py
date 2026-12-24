"""Where a Switch game keeps the moves of each Pokémon in battle.

The place is not a fixed number: it is worked out in the first battle, looking in the
records of the player's own Pokémon for the moves and PP that are already known from
the team. The same place is then used for the rival. Without a clear match there is no
result, and nothing is shown. Pure decoding, no reading.
"""
from __future__ import annotations

import struct
from typing import NamedTuple

MAX_PP = 64
# Known content of one record: its bytes, and the (move, saved PP) of that Pokémon.
Known = tuple[bytes, list[tuple[int, int]]]
Slots = list[tuple[int, int, int]]


class Layout(NamedTuple):
    first: int   # move of the first slot
    stride: int  # between slots
    pp: int      # from the move to its two PP bytes, current and maximum


def read_slots(raw: bytes, layout: Layout) -> Slots | None:
    """(move, PP, maximum) of each slot; None if any value is impossible."""
    found: Slots = []
    ended = False
    for slot in range(4):
        at = layout.first + slot * layout.stride
        if at + layout.pp + 2 > len(raw):
            return None
        move = struct.unpack_from('<H', raw, at)[0]
        if not move:
            ended = True
            continue
        low, high = sorted(raw[at + layout.pp:at + layout.pp + 2])  # Either order is accepted.
        if ended or move > 1000 or not 0 < high <= MAX_PP:
            return None
        found.append((move, low, high))
    return found or None


def _matches(raw: bytes, layout: Layout, moves: list[tuple[int, int]]) -> int | None:
    """How many slots have exactly the saved PP; None if the record contradicts them."""
    slots = read_slots(raw, layout)
    if slots is None or [move for move, _, _ in slots] != [move for move, _ in moves]:
        return None
    if any(not now <= saved <= most for (_, now, most), (_, saved) in zip(slots, moves)):
        return None
    return sum(now == saved for (_, now, _), (_, saved) in zip(slots, moves))


def find_layout(known: list[Known], strides: range = range(4, 66, 2)) -> Layout | None:
    """The place that best explains every record. One Pokémon needs at least two moves.

    Most PP must be exactly the saved ones: an empty byte beside the maximum would
    otherwise look like a move without PP.
    """
    known = [row for row in known if row[1]]
    if not known:
        return None
    raw, moves = max(known, key=lambda row: len(row[1]))
    if len(moves) < 2:
        return None
    best: tuple[int, Layout] | None = None
    total = sum(len(row[1]) for row in known)
    pattern, second = (struct.pack('<H', move) for move, _ in moves[:2])
    position = raw.find(pattern)
    while position >= 0:
        for stride in strides if position % 2 == 0 else ():
            if raw[position + stride:position + stride + 2] != second:
                continue
            for pp in range(2, min(stride - 1, 13)):
                layout = Layout(position, stride, pp)
                scores = [_matches(data, layout, slots) for data, slots in known]
                score = sum(value or 0 for value in scores)
                if None not in scores and 2 * score > total and (best is None or score > best[0]):
                    best = score, layout
        position = raw.find(pattern, position + 1)
    return best[1] if best else None
