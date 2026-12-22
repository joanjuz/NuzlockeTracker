"""Titles read through tracker.multigen and where each one keeps its data."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DSLayout:
    """Distances inside the save image that the game keeps in RAM.

    The image moves (always in Gen4), so there are no absolute addresses:
    the party is found first and the boxes must validate at this distance.
    """
    boxes_from_party: int
    box_stride: int


_GEN5 = DSLayout(0x400 - 0x18E08, 0x1000)
_DP = DSLayout(0xC104 - 0x98, 30 * 136)
_PLATINUM = DSLayout(0xCF30 - 0xA0, 30 * 136)
_HGSS = DSLayout(0xF700 - 0x98, 0x1000)


@dataclass(frozen=True)
class MultiGame:
    name: str
    family: str          # 'ds' or 'switch'
    generation: int
    region: str
    code: str            # DS cartridge code without the language, or Switch title id
    boxes: int
    max_species: int
    layout: DSLayout | None = None
    base_game: str | None = None   # ROM hacks: the title they are built on
    verified: bool = False         # read with a real game open, not only by structure
    save_pointer: int = 0          # Unity games: where the main module points to the save class
    battle_pointer: int = 0        # ...and to the running battle, when known


def _ds(name, generation, region, code, layout, **extra):
    return MultiGame(name, 'ds', generation, region, code, 18 if generation == 4 else 24,
                     493 if generation == 4 else 649, layout, **extra)


GAMES = {game.name: game for game in (
    _ds('Pokémon Diamond', 4, 'Sinnoh', 'ADA', _DP),
    _ds('Pokémon Pearl', 4, 'Sinnoh', 'APA', _DP),
    _ds('Pokémon Platinum', 4, 'Sinnoh', 'CPU', _PLATINUM),
    _ds('Renegade Platinum', 4, 'Sinnoh', 'CPU', _PLATINUM, base_game='Pokémon Platinum'),
    _ds('Pokémon HeartGold', 4, 'Johto', 'IPK', _HGSS),
    _ds('Sacred Gold', 4, 'Johto', 'IPK', _HGSS, base_game='Pokémon HeartGold'),
    _ds('Pokémon SoulSilver', 4, 'Johto', 'IPG', _HGSS),
    _ds('Pokémon Black', 5, 'Teselia', 'IRB', _GEN5),
    _ds('Pokémon White', 5, 'Teselia', 'IRA', _GEN5),
    _ds('Pokémon Black 2', 5, 'Teselia', 'IRE', _GEN5),
    _ds('Pokémon White 2', 5, 'Teselia', 'IRD', _GEN5, verified=True),
    _ds('Volt White 2', 5, 'Teselia', 'IRD', _GEN5, base_game='Pokémon White 2', verified=True),
    MultiGame('Pokémon Sword', 'switch', 8, 'Galar', '0100ABF008968000', 32, 898, verified=True),
    MultiGame('Pokémon Shield', 'switch', 8, 'Galar', '01008DB008C2C000', 32, 898),
    MultiGame('Brilliant Diamond', 'switch', 8, 'Sinnoh', '0100000011D90000', 40, 493, verified=True, save_pointer=0x4C64DC0,
              battle_pointer=0x4C5AC30),
    MultiGame('Shining Pearl', 'switch', 8, 'Sinnoh', '010018E011D92000', 40, 493, save_pointer=0x4E7BE98),
)}


def compatible(selected: str, detected: str | None) -> bool:
    """Whether the detected title can be the selected one (a hack looks like its base game)."""
    if detected is None or selected == detected:
        return True
    a, b = GAMES.get(selected), GAMES.get(detected)
    return a is not None and b is not None and (a.family, a.code) == (b.family, b.code)


# DeSmuME shows the cartridge's own name; hacks normally keep the original one.
_DS_TITLES = (('version 2', {'black': 'Pokémon Black 2', 'white': 'Pokémon White 2'}),
              ('edicion negra 2', 'Pokémon Black 2'), ('edicion blanca 2', 'Pokémon White 2'),
              ('platin', 'Pokémon Platinum'), ('heartgold', 'Pokémon HeartGold'), ('soulsilver', 'Pokémon SoulSilver'),
              ('black version', 'Pokémon Black'), ('white version', 'Pokémon White'),
              ('edicion negra', 'Pokémon Black'), ('edicion blanca', 'Pokémon White'),
              ('diamond version', 'Pokémon Diamond'), ('edicion diamante', 'Pokémon Diamond'),
              ('pearl version', 'Pokémon Pearl'), ('edicion perla', 'Pokémon Pearl'))


def title_hint(title: str) -> str | None:
    """Game from an emulator window title, already lowercase and without accents."""
    if 'ryujinx' in title:
        return next((g.name for g in GAMES.values() if g.family == 'switch' and g.code.lower() in title), None)
    if 'desmume' not in title:
        return None
    for needle, found in _DS_TITLES:
        if needle in title:
            if isinstance(found, str):
                return found
            return next((game for color, game in found.items() if color in title), None)
    return None
