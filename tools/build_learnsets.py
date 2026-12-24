"""Build data/Learnsets.json (moves learned by level); never used at runtime.

Source: PKHeX, same pinned commit as build_species_reference.py. A form is
stored only when its list differs from the one of the normal form.
"""
from __future__ import annotations

import json
import struct
from concurrent.futures import ThreadPoolExecutor

from build_species_reference import PKHEX_COMMIT, ROOT, SOURCES, download

BYTES = 'PKHeX.Core/Resources/byte/'
# key: (personal row size, offsets of form count and form index, last species)
GAMES = {'dp': (0x2C, 0x29, 0x2A, 493), 'pt': (0x2C, 0x29, 0x2A, 493), 'hgss': (0x2C, 0x29, 0x2A, 493),
         'bw': (0x3C, 0x20, 0x1C, 649), 'b2w2': (0x4C, 0x20, 0x1C, 649), 'xy': (0x40, 0x20, 0x1C, 721),
         'ao': (0x50, 0x20, 0x1C, 721), 'uu': (0x54, 0x20, 0x1C, 807), 'swsh': (0xB0, 0x20, 0x1E, 898), 'bdsp': (0x44, 0x20, 0x1E, 493)}


def rows(raw: bytes) -> list[list[int]]:
    """[move, level, move, level...] of each entry; level 0 means "when evolving"."""
    count = struct.unpack_from('<H', raw, 2)[0]
    width = next(w for w in (2, 4) if int.from_bytes(raw[4:4 + w], 'little') == 4 + (count + 1) * w)
    offsets = [int.from_bytes(raw[4 + i * width:4 + (i + 1) * width], 'little') for i in range(count + 1)]
    if offsets[-1] != len(raw):
        raise ValueError('Unexpected level-up table size')
    result = []
    for start, end in zip(offsets, offsets[1:]):
        size = (end - start) // 3
        moves = struct.unpack_from(f'<{size}H', raw, start)
        levels = raw[start + 2 * size:end]
        result.append([value for pair in zip(moves, levels) for value in pair])
    return result


def table(key: str) -> dict[str, list[int]]:
    size, count_at, index_at, maximum = GAMES[key]
    personal = download('kwsch/PKHeX', PKHEX_COMMIT, f'{BYTES}personal/personal_{key}')
    lists = rows(download('kwsch/PKHeX', PKHEX_COMMIT, f'{BYTES}levelup/lvlmove_{key}.pkl'))
    found = {}
    for species in range(1, maximum + 1):
        if not lists[species]:
            continue  # Not in this game.
        found[f'{species}:0'] = lists[species]
        base = personal[species * size:(species + 1) * size]
        index = int.from_bytes(base[index_at:index_at + 2], 'little')
        for form in range(1, base[count_at] if index else 0):
            at = index + form - 1
            if at < len(lists) and lists[at] and lists[at] != lists[species]:
                found[f'{species}:{form}'] = lists[at]
    return found


def main() -> None:
    with ThreadPoolExecutor(6) as pool:
        tables = dict(zip(GAMES, pool.map(table, GAMES)))
    target = ROOT / 'data' / 'Learnsets.json'
    output = {'schema_version': 1, 'sources': sorted(SOURCES, key=lambda s: s['url']), 'tables': tables}
    target.write_text(json.dumps(output, separators=(',', ':')) + '\n', encoding='utf-8', newline='\n')
    print({key: len(value) for key, value in tables.items()}, target.stat().st_size)


if __name__ == '__main__':
    main()
