"""Types, base stats, moves and wild Pokémon read from the player's own .nds.

The page reads only the few files listed in FILES (about 1 MB) and sends them
here; the ROM itself is never uploaded, copied or changed. Only the resulting
numbers are stored with the run.
"""
from __future__ import annotations

import base64
import binascii
import json
import os
import secrets
import struct
import threading
from pathlib import Path
from typing import Any

from ..game_data import STAT_KEYS, TYPE_NAMES
from .games import GAMES

FORMAT = 'progressive-tracker-rom-data'
SOURCE = 'Tu ROM'
UPLOAD_LIMIT = 8_000_000
FAIRY = 17
_GEN4 = {'personal': '/poketool/personal/', 'moves': '/poketool/waza/', 'encounters': '/fielddata/encountdata/'}
# cartridge code -> files inside the ROM; 'arm9' is not a file and is asked for apart
# (Pearl's folder is from public documentation: no cartridge was available to check it)
FILES: dict[str, dict[str, str]] = {
    'ADA': {'personal': _GEN4['personal'] + 'personal.narc', 'moves': _GEN4['moves'] + 'waza_tbl.narc',
            'encounters': _GEN4['encounters'] + 'd_enc_data.narc', 'learnsets': _GEN4['personal'] + 'wotbl.narc'},
    'APA': {'personal': '/poketool/personal_pearl/personal.narc|' + _GEN4['personal'] + 'personal.narc', 'moves': _GEN4['moves'] + 'waza_tbl.narc',
            'encounters': _GEN4['encounters'] + 'p_enc_data.narc',
            'learnsets': '/poketool/personal_pearl/wotbl.narc|' + _GEN4['personal'] + 'wotbl.narc'},
    'CPU': {'personal': _GEN4['personal'] + 'pl_personal.narc', 'moves': _GEN4['moves'] + 'pl_waza_tbl.narc',
            'encounters': _GEN4['encounters'] + 'pl_enc_data.narc', 'learnsets': _GEN4['personal'] + 'wotbl.narc'},
    'IPK': {'personal': '/a/0/0/2', 'moves': '/a/0/1/1', 'encounters': '/a/0/3/7', 'learnsets': '/a/0/3/3'},
    'IPG': {'personal': '/a/0/0/2', 'moves': '/a/0/1/1', 'encounters': '/a/1/3/6', 'learnsets': '/a/0/3/3'},
    'IRB': {'personal': '/a/0/1/6', 'moves': '/a/0/2/1', 'encounters': '/a/1/2/6', 'zones': '/a/0/1/2', 'learnsets': '/a/0/1/8'},
    'IRA': {'personal': '/a/0/1/6', 'moves': '/a/0/2/1', 'encounters': '/a/1/2/6', 'zones': '/a/0/1/2', 'learnsets': '/a/0/1/8'},
    'IRE': {'personal': '/a/0/1/6', 'moves': '/a/0/2/1', 'encounters': '/a/1/2/7', 'zones': '/a/0/1/2', 'learnsets': '/a/0/1/8'},
    'IRD': {'personal': '/a/0/1/6', 'moves': '/a/0/2/1', 'encounters': '/a/1/2/7', 'zones': '/a/0/1/2', 'learnsets': '/a/0/1/8'},
}
# Gen4 keeps the forms with their own stats after the last species and the eggs.
_FORMS4 = {(386, 1): 496, (386, 2): 497, (386, 3): 498, (413, 1): 499, (413, 2): 500, (487, 1): 501, (492, 1): 502,
           (479, 1): 503, (479, 2): 504, (479, 3): 505, (479, 4): 506, (479, 5): 507}
_ROW4 = 0x2C
# Map headers inside ARM9: usual address and number of maps. Other languages may move them.
_MAPS4 = {'ADA': (0xEEDBC, 559), 'APA': (0xEEDBC, 559), 'CPU': (0xE601C, 593), 'IPK': (0xF6BE0, 540), 'IPG': (0xF6BE0, 540)}


def narc(raw: bytes) -> list[bytes]:
    try:
        if raw[:4] != b'NARC':
            raise ValueError
        count = struct.unpack_from('<I', raw, 0x18)[0]
        table = 0x10
        data = table + struct.unpack_from('<I', raw, table + 4)[0]
        data += struct.unpack_from('<I', raw, data + 4)[0] + 8
        found = []
        for index in range(count):
            start, end = struct.unpack_from('<II', raw, 0x1C + 8 * index)
            if not start <= end <= len(raw) - data:
                raise ValueError
            found.append(raw[data + start:data + end])
        return found
    except (struct.error, ValueError):
        raise ValueError('Un archivo de la ROM no tiene el formato esperado.') from None


def unpack_arm9(raw: bytes) -> bytes:
    """HeartGold and SoulSilver ship it compressed from the end backwards."""
    if raw[-12:-8] == b'\x21\x06\xC0\xDE':
        raw = raw[:-12]
    if len(raw) < 8:
        return raw
    sizes, extra = struct.unpack_from('<II', raw, len(raw) - 8)
    header, packed = sizes >> 24, sizes & 0xFFFFFF
    if not extra or not 8 <= header <= packed <= len(raw) or extra > UPLOAD_LIMIT:
        return raw
    output = bytearray(raw) + bytearray(extra)
    source, target, stop = len(raw) - header, len(output), len(raw) - packed
    try:
        while source > stop:
            source -= 1
            flags = raw[source]
            for bit in range(8):
                if source <= stop:
                    break
                if flags & 0x80 >> bit:
                    source -= 2
                    value = raw[source] | raw[source + 1] << 8
                    distance = (value & 0xFFF) + 3
                    for _ in range((value >> 12) + 3):
                        target -= 1
                        output[target] = output[target + distance]
                else:
                    source -= 1
                    target -= 1
                    output[target] = raw[source]
    except IndexError:
        raise ValueError('No se pudo descomprimir la ROM.') from None
    return bytes(output)


def _species(files: list[bytes], generation: int, maximum: int) -> dict[str, list[list[int]]]:
    size = _ROW4 if generation == 4 else 0x3C
    if len(files) <= maximum or any(len(files[i]) < size for i in range(1, maximum + 1)):
        raise ValueError('La tabla de Pokémon de la ROM no tiene el tamaño esperado.')

    def row(raw: bytes) -> list[list[int]]:
        types = list(dict.fromkeys(raw[6:8]))
        if generation == 4:  # 9 is the unused "???", which hacks turn into Fairy.
            types = [FAIRY if t == 9 else t - 1 if t > 9 else t for t in types]
        if not raw[0] or max(types) > FAIRY:
            raise ValueError('La tabla de Pokémon de la ROM no es válida.')
        abilities = list(raw[0x16:0x18]) if generation == 4 else list(raw[0x18:0x1B])
        return [[raw[i] for i in (0, 1, 2, 4, 5, 3)], types, [a or abilities[0] for a in abilities]]
    found = {f'{i}:0': row(files[i]) for i in range(1, maximum + 1)}
    for (number, form), index in _forms(files, generation, maximum).items():
        if index < len(files) and len(files[index]) >= size and files[index][0]:
            found[f'{number}:{form}'] = row(files[index])
    return found


def _forms(files: list[bytes], generation: int, maximum: int) -> dict[tuple[int, int], int]:
    """(species, form) -> row, for the forms with their own data."""
    if generation == 4:
        return _FORMS4
    forms = {}
    for i in range(1, maximum + 1):
        first, count = struct.unpack_from('<H', files[i], 0x1C)[0], files[i][0x20]
        if first:
            forms.update({(i, form): first + form - 1 for form in range(1, count)})
    return forms


def _learnsets(files: list[bytes], generation: int, maximum: int, forms: dict[tuple[int, int], int]) -> dict[str, list[int]]:
    """[move, level, move, level...] of each species, and of the forms whose list is different."""
    last = 467 if generation == 4 else 559

    def row(raw: bytes) -> list[int]:
        found: list[int] = []
        # Gen4 packs the level above the 9 bits of the move; Gen5 uses two numbers.
        pairs = (((v & 0x1FF, v >> 9) if v != 0xFFFF else (0xFFFF, 0) for v, in struct.iter_unpack('<H', raw[:len(raw) // 2 * 2])) if generation == 4
                 else struct.iter_unpack('<HH', raw[:len(raw) // 4 * 4]))
        for move, level in pairs:
            if move == 0xFFFF:
                break
            if move > last:
                raise ValueError('La tabla de movimientos por nivel de la ROM no es válida.')
            if move and level <= 100:  # Hacks switch entries off with move 0 or an impossible level.
                found += [move, level]
        return found
    if len(files) <= maximum:
        raise ValueError('La tabla de movimientos por nivel de la ROM no tiene el tamaño esperado.')
    result = {f'{i}:0': row(files[i]) for i in range(1, maximum + 1)}
    for (number, form), index in forms.items():
        own = row(files[index]) if index < len(files) else []
        if own and own != result[f'{number}:0']:
            result[f'{number}:{form}'] = own
    return result


def _moves(files: list[bytes], generation: int, fairy: bool) -> dict[str, list[Any]]:
    """[type or None, category (0 status, 1 physical, 2 special), power, accuracy, PP, priority]"""
    size, last = (16, 467) if generation == 4 else (36, 559)
    if len(files) <= last or any(len(files[i]) < size for i in range(1, last + 1)):
        raise ValueError('La tabla de movimientos de la ROM no tiene el tamaño esperado.')
    found = {}
    for number in range(1, last + 1):
        raw = files[number]
        if generation == 4:
            category, power, kind, accuracy, pp = {0: 1, 1: 2, 2: 0}.get(raw[2], -1), raw[3], raw[4], raw[5], raw[6]
            priority = struct.unpack_from('b', raw, 10)[0]
            kind = (FAIRY if fairy else None) if kind == 9 else kind - 1 if kind > 9 else kind
        else:
            kind, category, power, accuracy, pp = raw[0], raw[2], raw[3], raw[4], raw[5]
            priority = struct.unpack_from('b', raw, 6)[0]
        if category not in (0, 1, 2) or kind is not None and kind > FAIRY:
            raise ValueError('La tabla de movimientos de la ROM no es válida.')
        found[str(number)] = [kind, category, power if power > 1 else None, accuracy if 0 < accuracy <= 100 else None, pp, priority]
    return found


def _maps4(code: str, arm9: bytes, tables: int) -> dict[int, set[int]]:
    """place number -> encounter tables"""
    compact = code in ('IPK', 'IPG')
    data = unpack_arm9(arm9)
    start, count = _MAPS4[code]
    none = 0xFF if compact else 0xFFFF
    encounter_at = 0 if compact else 14

    def read(base: int) -> tuple[int, dict[int, set[int]]]:
        places: dict[int, set[int]] = {}
        good, bad = 0, 0
        for at in range(base, base + count * 24, 24):
            table = data[at] if compact else struct.unpack_from('<H', data, at + encounter_at)[0]
            if table == none or table < tables:
                good += 1
            else:
                bad += 1
                if bad > count * .05:
                    break
            if table < tables:
                places.setdefault(data[at + 18], set()).add(table)
        return good, places
    # Same table a little earlier or later in other languages and revisions.
    best: tuple[int, int, dict[int, set[int]]] = (0, 0, {})
    for shift in sorted(range(-0x4000, 0x4000, 4), key=abs):
        base = start + shift
        if base < 0 or base + count * 24 > len(data):
            continue
        good, places = read(base)
        used = len(set().union(*places.values())) if places else 0
        if good >= count * .95 and used > best[0]:
            best = (used, base, places)
        if not shift and used > tables * .6 and good >= count * .95:
            break
    if best[0] <= tables * .6:
        raise ValueError('No se encontró la lista de mapas de esta ROM.')
    return best[2]


def _maps5(zones: bytes, tables: int, short: bool) -> dict[int, set[int]]:
    places: dict[int, set[int]] = {}
    for at in range(0, len(zones) - 47, 48):
        table = zones[at + 0x14] if short else struct.unpack_from('<H', zones, at + 0x14)[0]
        if table < tables:
            places.setdefault(zones[at + 0x1A], set()).add(table)
    if len(set().union(*places.values()) if places else ()) <= tables * .6:
        raise ValueError('No se encontró la lista de mapas de esta ROM.')
    return places


Slot = tuple[int, int, int, int]


def _slots_dp(raw: bytes) -> list[tuple[str, list[Slot]]]:
    values = struct.unpack_from('<106I', raw.ljust(424, b'\0'))
    walk = [(species, 0, level, level) for level, species in zip(values[1:25:2], values[2:25:2])]
    level = [slot[2] for slot in walk]

    def at(first: int, count: int) -> list[Slot]:  # Species that take the place of an ordinary slot.
        return [(species, 0, min(level), max(level)) for species in values[first:first + count]]

    def water(first: int) -> list[Slot]:
        rows = zip(values[first + 1:first + 11:2], values[first + 2:first + 11:2])
        return [(species, 0, levels >> 8 & 0xFF, levels & 0xFF) for levels, species in rows]
    result = []
    if values[0]:
        result += [('Caminando', walk), ('Solo de día', at(27, 2)), ('Solo de noche', at(29, 2)), ('Enjambre', at(25, 2)),
                   ('Pokéradar', at(31, 4)), ('Con un cartucho de GBA', at(41, 10))]
    for name, first in (('Surf', 51), ('Caña Vieja', 73), ('Caña Buena', 84), ('Supercaña', 95)):
        if values[first]:
            result.append((name, water(first)))
    return result


def _slots_hgss(raw: bytes) -> list[tuple[str, list[Slot]]]:
    raw = raw.ljust(196, b'\0')
    levels = raw[8:20]
    result = []
    if raw[0]:
        for name, first in (('Mañana', 20), ('Día', 44), ('Noche', 68)):
            species = struct.unpack_from('<12H', raw, first)
            result.append((name, [(s, 0, level, level) for s, level in zip(species, levels)]))
        low, high = min(levels), max(levels)
        for name, first in (('Sonido Hoenn', 92), ('Sonido Sinnoh', 96)):
            result.append((name, [(s, 0, low, high) for s in struct.unpack_from('<2H', raw, first)]))
    for index, name, first, count in ((1, 'Surf', 100, 5), (2, 'Golpe Roca', 120, 2), (3, 'Caña Vieja', 128, 5),
                                      (4, 'Caña Buena', 148, 5), (5, 'Supercaña', 168, 5)):
        if raw[index]:
            result.append((name, [(s, 0, low, high) for low, high, s in struct.iter_unpack('<BBH', raw[first:first + count * 4])]))
    return result


def _slots_5(raw: bytes) -> list[tuple[str, list[Slot]]]:
    result = []
    for season in range(0, len(raw) - 231, 232):
        at = season + 8
        for index, (name, count) in enumerate((('Caminando', 12), ('Hierba alta', 12), ('Hierba que se mueve o polvo', 12), ('Surf', 5),
                                               ('Surf en agua agitada', 5), ('Supercaña', 5), ('Supercaña en agua agitada', 5))):
            if raw[season + index]:
                result.append((name, [(s & 0x7FF, s >> 11, low, high)
                                      for s, low, high in struct.iter_unpack('<HBB', raw[at:at + count * 4])]))
            at += count * 4
    return result


def _encounters(places: dict[int, set[int]], tables: list[bytes], code: str, maximum: int) -> dict[str, list[list[Any]]]:
    read = _slots_5 if code.startswith('IR') else _slots_hgss if code in ('IPK', 'IPG') else _slots_dp
    found = {}
    for place, numbers in sorted(places.items()):
        methods: dict[str, dict[tuple[int, int], list[int]]] = {}
        for number in sorted(numbers):
            for method, slots in read(tables[number]):
                known = methods.setdefault(method, {})
                for species, form, low, high in slots:
                    if not 0 < species <= maximum:
                        continue
                    low, high = min(low, high), max(low, high)
                    levels = known.setdefault((species, form), [low, high])
                    levels[:] = [min(levels[0], low), max(levels[1], high)]
        rows = [[method, [[*key, *levels] for key, levels in species.items()]] for method, species in methods.items() if species]
        if rows:
            found[str(place)] = rows
    return found


def parse(code: str, parts: dict[str, bytes]) -> dict[str, Any]:
    key = code[:3]
    if key not in FILES:
        raise ValueError('Esta ROM no es de un juego de DS compatible.')
    generation = 5 if key.startswith('IR') else 4
    maximum = 649 if generation == 5 else 493
    people = narc(parts['personal'])
    species = _species(people, generation, maximum)
    fairy = any(FAIRY in row[1] for row in species.values())
    tables = narc(parts['encounters'])
    document = {'species': species, 'moves': _moves(narc(parts['moves']), generation, fairy), 'learnsets': {}, 'encounters': {}, 'warning': ''}
    warnings = []
    try:
        document['learnsets'] = _learnsets(narc(parts['learnsets']), generation, maximum, _forms(people, generation, maximum))
    except (ValueError, struct.error):
        warnings.append('No se pudieron leer los movimientos por nivel de esta ROM; se muestran los del juego original.')
    try:
        places = (_maps5(b''.join(narc(parts['zones'])), len(tables), key in ('IRE', 'IRD')) if generation == 5
                  else _maps4(key, parts['arm9'], len(tables)))
        document['encounters'] = _encounters(places, tables, key, maximum)
    except (ValueError, struct.error, IndexError):
        # Heavily changed hacks may move their maps; the rest is still useful.
        warnings.append('No se pudieron relacionar los encuentros con las rutas de esta ROM.')
    document['warning'] = ' '.join(warnings)
    return document


def _valid(document: Any) -> bool:
    try:
        ok = document['format'] == FORMAT and document['version'] == 1 and document['game'] in GAMES
        ok = ok and all(len(s) == 6 and all(type(v) is int for v in (*s, *t, *a)) and t and max(t) <= FAIRY and min(t) >= 0
                        for s, t, a in document['species'].values())
        ok = ok and all(len(row) == 6 and (row[0] is None or 0 <= row[0] <= FAIRY) and row[1] in (0, 1, 2) for row in document['moves'].values())
        # Added in v1.9: files saved by earlier versions do not have it.
        ok = ok and all(len(row) % 2 == 0 and all(type(v) is int and v >= 0 for v in row) for row in document.get('learnsets', {}).values())
        return bool(ok and all(isinstance(m, str) and all(len(s) == 4 for s in rows)
                               for place in document['encounters'].values() for m, rows in place))
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


class RomDataManager:
    """What was read from one ROM, stored with the run and used only for its game."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)
        self.document: dict[str, Any] | None = None
        self.error = ''
        self._lock = threading.RLock()
        if self.path.is_file():
            try:
                document = json.loads(self.path.read_text(encoding='utf-8'))
                if not _valid(document):
                    raise ValueError
                self.document = document
            except (OSError, ValueError):
                self.error = 'No se pudieron leer los datos guardados de la ROM. Vuelve a elegir el archivo.'

    def active(self, game: Any) -> bool:
        return self._active(game) is not None

    def _active(self, game: Any) -> dict[str, Any] | None:
        document = self.document
        return document if document is not None and document['game'] == game else None

    def status(self, game: str) -> dict[str, Any]:
        document = self.document
        loaded = document is not None
        result: dict[str, Any] = {'loaded': loaded, 'active': self.active(game), 'error': self.error}
        if document is not None:
            result.update(game=document['game'], file=document['file'], warning=document['warning'],
                          counts={k: len(document[k]) for k in ('species', 'moves', 'encounters')})
        return result

    @staticmethod
    def request(game: Any) -> dict[str, Any]:
        """What the page must read from the ROM of this game."""
        profile = GAMES.get(game) if isinstance(game, str) else None
        if profile is None or profile.code not in FILES:
            return {'code': None, 'files': None}
        return {'code': profile.code, 'files': {name: path.split('|') for name, path in FILES[profile.code].items()}}

    def load(self, game: Any, code: Any, file: Any, parts: Any) -> None:
        """Check everything first; a failed import keeps the previous data."""
        profile = GAMES.get(game) if isinstance(game, str) else None
        if profile is None or profile.code not in FILES:
            raise ValueError('Elige primero un juego de DS en Conexión.')
        if not isinstance(code, str) or code[:3] != profile.code:
            raise ValueError(f'Esa ROM no corresponde a {game}. Elige el juego correcto y vuelve a intentarlo.')
        wanted = {*FILES[profile.code], 'arm9'}
        if not isinstance(parts, dict) or set(parts) != wanted:
            raise ValueError('Faltan datos de la ROM.')
        try:
            raw = {name: base64.b64decode(parts[name], validate=True) for name in wanted}
        except (TypeError, ValueError, binascii.Error):
            raise ValueError('Los datos de la ROM llegaron incompletos.') from None
        name = ''.join(c for c in file if c.isprintable())[:120] if isinstance(file, str) else ''
        document = {'format': FORMAT, 'version': 1, 'game': game, 'code': code[:4], 'file': name, **parse(code, raw)}
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_name(self.path.name + '.' + secrets.token_hex(8) + '.tmp')
            try:
                temporary.write_text(json.dumps(document, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
                os.replace(temporary, self.path)
            finally:
                temporary.unlink(missing_ok=True)
            self.document, self.error = document, ''

    def remove(self) -> None:
        with self._lock:
            self.path.unlink(missing_ok=True)
            self.document, self.error = None, ''

    def species(self, number: Any, form: Any, game: str) -> dict[str, Any] | None:
        document = self._active(game)
        if document is None:
            return None
        # A form without its own row looks different but shares the normal one.
        row = document['species'].get(f'{number}:{form}') or document['species'].get(f'{number}:0')
        if row is None:
            return None
        return {'base_stats': dict(zip(STAT_KEYS.values(), row[0])), 'types': [TYPE_NAMES[t] for t in row[1]], 'abilities': list(row[2])}

    def move(self, number: Any, game: str) -> dict[str, Any] | None:
        document = self._active(game)
        row = document['moves'].get(str(number)) if document else None
        if row is None:
            return None
        kind, category, power, accuracy, pp, priority = row
        return {**({} if kind is None else {'type': TYPE_NAMES[kind]}), 'category': ('Estado', 'Físico', 'Especial')[category],
                'power': power, 'accuracy': accuracy, 'pp': pp, 'priority': priority, 'source': SOURCE, 'rom_override': True}

    def learnset(self, number: Any, form: Any, game: str) -> list[int] | None:
        document = self._active(game)
        rows = document.get('learnsets', {}) if document else {}
        return rows.get(f'{number}:{form}') or rows.get(f'{number}:0')

    def encounters(self, game: str) -> dict[str, list[list[Any]]]:
        document = self._active(game)
        return document['encounters'] if document else {}
