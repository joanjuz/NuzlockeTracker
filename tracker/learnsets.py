"""Moves each Pokémon learns by level: from the player's ROM or the bundled reference."""
from __future__ import annotations

import json
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

from .multigen import reference as multigen
from .species_reference import GAMES, LABELS

DATA = Path(__file__).resolve().parent.parent / 'data' / 'Learnsets.json'


@lru_cache(maxsize=1)
def _tables() -> dict[str, dict[str, list[int]]]:
    try:
        data = json.loads(DATA.read_text(encoding='utf-8'))
        return data['tables'] if data['schema_version'] == 1 else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def reference(species: int, form: int, game: str) -> tuple[list[int], str] | None:
    """Original list of that game and its label; None when the species is not in it."""
    key = GAMES.get(game) or multigen.TABLES.get(game)
    table = _tables().get(key or '', {})
    # Only the forms with their own list are stored.
    row = table.get(f'{species}:{form}') or table.get(f'{species}:0')
    return None if row is None or key is None else (row, f'Referencia {LABELS.get(key) or multigen.LABELS[key]}')


def learned(row: Sequence[int], level: int | None) -> list[tuple[int, int]]:
    """(move, level) known up to ``level``, the latest first. Without a level, the whole list.

    A move that appears several times keeps the last level already reached.
    Level 0 is a move taught by evolving.
    """
    last: dict[int, int] = {}
    for move, at in zip(row[::2], row[1::2]):
        if level is None or at <= level:
            last[move] = max(at, last.get(move, 0))
    return sorted(last.items(), key=lambda item: -item[1])
