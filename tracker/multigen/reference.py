"""Bundled names, places and moves of the DS and Switch games (offline)."""
from __future__ import annotations

import copy
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from .games import GAMES, MultiGame

DATA = Path(__file__).resolve().parents[2] / 'data' / 'Multigen_Reference.json'
# cartridge code or title id -> (species table, place names, route list)
_KEYS = {
    'ADA': ('dp', 'gen4', 'diamond'), 'APA': ('dp', 'gen4', 'pearl'), 'CPU': ('pt', 'gen4', 'platinum'),
    'IPK': ('hgss', 'gen4', 'heartgold'), 'IPG': ('hgss', 'gen4', 'soulsilver'),
    'IRB': ('bw', 'gen5', 'black'), 'IRA': ('bw', 'gen5', 'white'),
    'IRE': ('b2w2', 'gen5', 'black-2'), 'IRD': ('b2w2', 'gen5', 'white-2'),
    '0100ABF008968000': ('swsh', 'swsh', 'swsh'), '01008DB008C2C000': ('swsh', 'swsh', 'swsh'),
    '0100000011D90000': ('bdsp', 'bdsp', 'bdsp'), '010018E011D92000': ('bdsp', 'bdsp', 'bdsp'),
}
# "Origin game" stored in each Pokémon -> place names
_ORIGINS = {7: 'gen4', 8: 'gen4', 10: 'gen4', 11: 'gen4', 12: 'gen4',
            20: 'gen5', 21: 'gen5', 22: 'gen5', 23: 'gen5', 44: 'swsh', 45: 'swsh', 48: 'bdsp', 49: 'bdsp'}
TABLES = {name: _KEYS[game.code][0] for name, game in GAMES.items()}
LABELS = {'dp': 'Diamante/Perla', 'pt': 'Platino', 'hgss': 'HeartGold/SoulSilver', 'bw': 'Negro/Blanco',
          'b2w2': 'Negro 2/Blanco 2', 'swsh': 'Espada/Escudo',
          'bdsp': 'Diamante Brillante/Perla Reluciente'}


@lru_cache(maxsize=1)
def _data() -> dict[str, Any]:
    return json.loads(DATA.read_text(encoding='utf-8'))


def species_tables() -> dict[str, Any]:
    return _data()['tables']


def move(number: int) -> dict[str, Any] | None:
    return copy.deepcopy(_data()['moves'].get(str(number)))


def _name(places: str, number: int) -> str | None:
    banks = _data()['places'][places]
    bank = max(int(b) for b in banks if int(b) <= number)
    names = banks[str(bank)]
    index = number - bank
    if index >= len(names) or not names[index]:
        return None
    name = names[index]
    # Galar stores the area at an even index and its wider zone at the next one.
    if places == 'swsh' and bank == 0 and index % 2 == 0 and index + 1 < len(names) and names[index + 1]:
        name += f' · {names[index + 1]}'
    return name


def location_name(number: int, origin_version: int) -> str | None:
    """None when the Pokémon comes from a game this module does not cover."""
    places = _ORIGINS.get(origin_version)
    if places is None:
        return None
    return _name(places, number) or f'Lugar ID {number}'


def routes(game: MultiGame) -> dict[str, Any]:
    _, places, key = _KEYS[game.code]
    groups = [[ids] if type(ids) is int else ids for ids in _data()['routes'][key]]
    entries = [{'id': ids[0], 'ids': ids, 'name': _name(places, ids[0]) or f'Lugar ID {ids[0]}', 'story_order': order}
               for order, ids in enumerate(groups, 1)]
    return {'schema_version': 1, 'game': game.name, 'region': game.region,
            'game_key': 'multigen-' + game.name.lower().replace('é', 'e').replace(' ', '-'),
            'sources': ['PKHeX', 'PokéAPI'], 'routes': entries,
            'order_note': 'Lugares con Pokémon salvajes, en el orden interno del juego y no en el de la historia.'}
