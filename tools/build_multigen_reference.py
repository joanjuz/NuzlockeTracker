"""Build data/Multigen_Reference.json (DS and Switch); never used at runtime.

Base stats, types, abilities and place names come from PKHeX; new moves and
the places with wild Pokémon of each DS version, from PokeAPI. Same pinned
commits as build_species_reference.py.
"""
from __future__ import annotations

import csv
import io
import json
from concurrent.futures import ThreadPoolExecutor

from build_species_reference import PKHEX_COMMIT, POKEAPI_COMMIT, ROOT, SOURCES, download

TEXT = 'PKHeX.Core/Resources/text/locations/'
PLACES = {
    'gen4': {bank: f'gen4/text_hgss_{bank:05}_es.txt' for bank in (0, 2000, 3000)},
    'gen5': {bank: f'gen5/text_bw2_{bank:05}_es.txt' for bank in (0, 30000, 40000, 60000)},
    'swsh': {bank: f'gen8/text_swsh_{bank:05}_es.txt' for bank in (0, 30000, 40000, 60000)},
    'bdsp': {bank: f'gen8b/text_bdsp_{bank:05}_es.txt' for bank in (0, 30000, 40000, 60000)},
}
# key: (row size, generation, last species)
# Places with wild Pokémon in the cartridge that PokéAPI does not number:
# Safari Zone, Mt. Silver Cave, Cliff Cave and Cliff Edge Gate.
JOHTO_EXTRA = (202, 219, 228, 234)
PERSONAL = {'dp': (0x2C, 4, 493), 'pt': (0x2C, 4, 493), 'hgss': (0x2C, 4, 493),
            'bw': (0x3C, 5, 649), 'b2w2': (0x4C, 5, 649), 'swsh': (0xB0, 8, 898), 'bdsp': (0x44, 8, 493)}
# DS version -> (place names, PokeAPI version ids)
ROUTES = {'diamond': ('gen4', 12), 'pearl': ('gen4', 13), 'platinum': ('gen4', 14),
          'heartgold': ('gen4', 15), 'soulsilver': ('gen4', 16), 'black': ('gen5', 17),
          'white': ('gen5', 18), 'black-2': ('gen5', 21), 'white-2': ('gen5', 22)}


def records(raw: bytes, size: int, generation: int, maximum: int) -> dict[str, list[list[int]]]:
    if len(raw) % size:
        raise ValueError('Unexpected personal-table size')
    count_at, index_at = {4: (0x29, 0x2A), 5: (0x20, 0x1C), 8: (0x20, 0x1E)}[generation]
    output = {}
    for species in range(1, maximum + 1):
        base = raw[species * size:(species + 1) * size]
        index = int.from_bytes(base[index_at:index_at + 2], 'little')
        for form in range(max(1, base[count_at])):
            at = index + form - 1 if form and index else species
            row = raw[at * size:(at + 1) * size]
            if len(row) != size or not row[0]:
                continue
            types = list(dict.fromkeys(row[6:8]))
            if generation == 4:  # PKHeX already removed the unused ??? type of the ROM.
                abilities = list(row[0x16:0x18])
            elif generation == 5:
                abilities = list(row[0x18:0x1B])
            else:
                abilities = [int.from_bytes(row[i:i + 2], 'little') for i in (0x18, 0x1A, 0x1C)]
            output[f'{species}:{form}'] = [[row[i] for i in (0, 1, 2, 4, 5, 3)], types, abilities]
    return output


def pokeapi(name: str) -> list[dict[str, str]]:
    raw = download('PokeAPI/pokeapi', POKEAPI_COMMIT, f'data/v2/csv/{name}.csv')
    return list(csv.DictReader(io.StringIO(raw.decode('utf-8'))))


def moves(rows, names, flavors) -> dict[str, dict]:
    """Moves introduced after Gen7; the older ones are already bundled."""
    from sys import path
    path.insert(0, str(ROOT))
    from tracker.game_data import TYPE_NAMES
    order = ('normal fighting flying poison ground rock bug ghost steel fire water grass '
             'electric psychic ice dragon dark fairy').split()
    assert len(order) == len(TYPE_NAMES)
    spanish = {row['move_id']: row['name'] for row in names if row['local_language_id'] == '7'}
    texts = {}
    for row in flavors:  # Later version groups overwrite earlier ones.
        if row['language_id'] == '7':
            texts[row['move_id']] = ' '.join(row['flavor_text'].split())
    output = {}
    for row in rows:
        number = int(row['id'])
        if not 728 < number <= 920 or not 1 <= int(row['type_id']) <= 18:
            continue
        integer = lambda key: int(row[key]) if row[key] else None  # noqa: E731
        output[row['id']] = {
            'id': number, 'name': spanish.get(row['id'], row['identifier']), 'type': TYPE_NAMES[int(row['type_id']) - 1],
            'category': {'1': 'Estado', '2': 'Físico', '3': 'Especial'}[row['damage_class_id']],
            'power': integer('power'), 'pp': integer('pp'), 'accuracy': integer('accuracy'),
            'priority': int(row['priority']), 'effect_chance': integer('effect_chance'),
            'description': texts.get(row['id'], ''), 'source': 'PokéAPI'}
    return output


def main() -> None:
    names = ['moves', 'move_names', 'move_flavor_text', 'encounters', 'location_areas', 'location_game_indices', 'locations']
    with ThreadPoolExecutor(6) as pool:
        tables = dict(zip(PERSONAL, pool.map(
            lambda item: records(download('kwsch/PKHeX', PKHEX_COMMIT, 'PKHeX.Core/Resources/byte/personal/personal_' + item[0]),
                                 *item[1]), PERSONAL.items())))
        jobs = [(game, bank, path) for game, banks in PLACES.items() for bank, path in banks.items()]
        texts = list(pool.map(lambda job: download('kwsch/PKHeX', PKHEX_COMMIT, TEXT + job[2]).decode('utf-8-sig').splitlines(), jobs))
        data = dict(zip(names, pool.map(pokeapi, names)))
    places: dict[str, dict[str, list[str]]] = {}
    for (game, bank, _), lines in zip(jobs, texts):
        places.setdefault(game, {})[str(bank)] = lines
    area_location = {row['id']: row['location_id'] for row in data['location_areas']}
    indices: dict[tuple[str, str], set[int]] = {}
    for row in data['location_game_indices']:
        indices.setdefault((row['generation_id'], row['location_id']), set()).add(int(row['game_index']))
    routes = {}
    for key, (game, version) in ROUTES.items():
        found = {area_location[row['location_area_id']] for row in data['encounters'] if row['version_id'] == str(version)}
        ids = sorted({i for location in found for i in indices.get((game[3:], location), ())})
        routes[key] = sorted({*ids, *JOHTO_EXTRA}) if key in ('heartgold', 'soulsilver') else ids
    # PokeAPI has no internal place numbers for Galar: keep the outdoor areas,
    # caves and the starter's town, not cities, stations or stadiums.
    galar = places['swsh']['0']
    urban = ('Lugar', 'Ciudad', 'Estación', 'Est. ', 'Estadio', 'Sede', 'Antesala', 'Torre', 'Dojo', 'Punto de',
             'Nido', 'Supernido', 'Villa', 'Pueblo', 'Templo')
    routes['swsh'] = [i for i in range(6, len(galar), 2) if galar[i] and (i == 6 or not galar[i].startswith(urban))]
    # Every map of these games has its own number: group them under one name. The
    # places are those of the originals plus the hideaways of the Grand Underground.
    wild = {places['gen4']['0'][i] for i in routes['diamond']}
    groups: dict[str, list[int]] = {}
    for i, name in enumerate(places['bdsp']['0']):
        if name in wild or name.startswith(('Ruta ', 'Grutas del Subsuelo (C')) or i in range(422, 429):
            groups.setdefault(name, []).append(i)
    routes['bdsp'] = list(groups.values())
    order = ['gen4', 'gen5', 'swsh', 'bdsp']
    output = {'schema_version': 1, 'sources': sorted(SOURCES, key=lambda s: s['url']), 'tables': tables,
              'moves': moves(data['moves'], data['move_names'], data['move_flavor_text']),
              'places': {key: places[key] for key in order}, 'routes': routes}
    target = ROOT / 'data' / 'Multigen_Reference.json'
    target.write_text(json.dumps(output, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    print({k: len(v) for k, v in tables.items()}, len(output['moves']), target.stat().st_size)
    for key, ids in routes.items():
        print(key, len(ids), [places[ROUTES.get(key, (key,))[0]]['0'][i if type(i) is int else i[0]] for i in ids][:14])


if __name__ == '__main__':
    main()
