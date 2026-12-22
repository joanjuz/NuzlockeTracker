"""PK4, PK5 and PK8 decoding, to the same dictionary decode_slot() gives for PK6/PK7.

Offsets follow PKHeX. All of them share the 3DS block order and LCRNG; what
changes is the seed (checksum on DS, encryption constant on Switch), the block
size and where each field lives.
"""
from __future__ import annotations

import struct
from datetime import date
from typing import Any

from tracker.pokemon import NATURES, PERMUTATIONS, crypt

Pokemon = dict[str, Any]


class InvalidPokemon(ValueError):
    pass


def _gen4_characters() -> dict[int, str]:
    """Western part of the Gen4 character table (it is not Unicode)."""
    table = {0x1DE: ' ', 0x1D0: '@', 0x1D2: '%'}
    runs = ((0x121, '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'),
            (0x15F, ''.join(map(chr, range(0xC0, 0x100))) + 'ŒœŞşªº'),
            (0x1A9, '¡¿!?,.…·/‘’“”„«»()♂♀+-*#=&~:;'))
    for start, text in runs:
        table.update({start + i: c for i, c in enumerate(text)})
    return table


GEN4_CHARACTERS = _gen4_characters()


def gen4_text(raw: bytes) -> str:
    out = []
    for value in struct.unpack('<%dH' % (len(raw) // 2), raw):
        if value == 0xFFFF:
            break
        out.append(GEN4_CHARACTERS.get(value, '?'))
    return ''.join(out)


def utf16_text(raw: bytes) -> str:
    return raw.decode('utf-16-le', errors='replace').split('\0')[0].split('\uffff')[0]


def _decrypt(raw: bytes, size: int, seed: int, key: int) -> bytes:
    """Header plus the four blocks in order, once the checksum has been verified."""
    checksum = struct.unpack_from('<H', raw, 6)[0]
    body = crypt(raw[8:size], seed)
    if sum(struct.unpack('<%dH' % (len(body) // 2), body)) & 0xFFFF != checksum:
        raise InvalidPokemon('Checksum incorrecto; captura descartada.')
    block = len(body) // 4
    order = PERMUTATIONS[((key >> 13) & 31) % 24]
    return raw[:8] + b''.join(body[order.index(k) * block:(order.index(k) + 1) * block] for k in range(4))


def _date(data: bytes, offset: int) -> str | None:
    try:
        return date(2000 + data[offset], data[offset + 1], data[offset + 2]).isoformat()
    except ValueError:
        return None


def _party_stats(level: int, hp: int, values: tuple[int, ...]) -> Pokemon:
    maximum, attack, defense, speed, special_attack, special_defense = values
    if not 1 <= level <= 100 or not 0 < maximum <= 999 or hp > maximum:
        raise InvalidPokemon('Estadísticas inconsistentes; vuelve a leer.')
    return {'level': level, 'hp': hp, 'max_hp': maximum,
            'stats': {'ATQ': attack, 'DEF': defense, 'VEL': speed, 'ATE': special_attack, 'DEE': special_defense}}


def _common(data: bytes, slot: int, ivs: int) -> Pokemon:
    species, item, tid, sid = struct.unpack_from('<4H', data, 8)
    return {'slot': slot, 'species_id': species, 'species': f'Especie #{species}', 'item_id': item,
            'iv': [(ivs >> (i * 5)) & 31 for i in range(6)], 'egg': bool(ivs & (1 << 30)),
            'ot_id': tid | sid << 16, 'checksum_valid': True,
            'level': None, 'hp': None, 'max_hp': None, 'stats': None}


DS_STORED = 136
DS_PARTY = {4: 236, 5: 220}


def decode_ds(raw: bytes, slot: int, generation: int) -> Pokemon | None:
    """One PK4/PK5. ``raw`` is 136 bytes for a box slot or the full party size."""
    if not any(raw[:DS_STORED]):
        return None
    pid, sanity, checksum = struct.unpack_from('<IHH', raw)
    # Bit 2 marks the checksum-failed "bad egg"; bits 0-1 mean decrypted in place
    # for a moment by the game: read again later.
    if sanity:
        raise InvalidPokemon('Estructura no válida; vuelve a leer.')
    data = _decrypt(raw, DS_STORED, checksum, pid)
    species = struct.unpack_from('<H', data, 8)[0]
    if species == 0:
        return None
    if species > (493 if generation == 4 else 649):
        raise InvalidPokemon('Especie fuera del juego.')
    nature = pid % 25 if generation == 4 else data[0x41]
    if nature > 24:
        raise InvalidPokemon('Naturaleza no válida.')
    tid, sid = struct.unpack_from('<2H', data, 0x0C)
    met, egg_met = struct.unpack_from('<H', data, 0x80)[0], struct.unpack_from('<H', data, 0x7E)[0]
    if generation == 4:  # Platinum and HGSS keep the real place in separate fields.
        egg_met = struct.unpack_from('<H', data, 0x44)[0] or egg_met
        met = struct.unpack_from('<H', data, 0x46)[0] or met
    result = _common(data, slot, struct.unpack_from('<I', data, 0x38)[0])
    result.update(
        nickname=(gen4_text if generation == 4 else utf16_text)(data[0x48:0x5E]), nature=NATURES[nature],
        ability_id=data[0x15], moves=list(struct.unpack_from('<4H', data, 0x28)), move_pp=list(data[0x30:0x34]),
        move_pp_ups=list(data[0x34:0x38]), ev=list(data[0x18:0x1E]), form=data[0x40] >> 3,
        gender=(data[0x40] >> 1) & 3, shiny=(tid ^ sid ^ (pid & 0xFFFF) ^ (pid >> 16)) < 8,
        encryption_constant=pid, met_location_id=met, egg_location_id=egg_met, met_level=data[0x84] & 127,
        met_date=_date(data, 0x7B), origin_version=data[0x5F])
    if len(raw) >= DS_STORED + 20:
        tail = crypt(raw[DS_STORED:DS_STORED + 20], pid)
        result.update(_party_stats(tail[4], struct.unpack_from('<H', tail, 6)[0], struct.unpack_from('<6H', tail, 8)))
    return result


NX_STORED = 0x148
NX_PARTY = 0x158


def decode_pk8(raw: bytes, slot: int, max_species: int = 898, party: bool = True) -> Pokemon | None:
    """One PK8/PB8. Boxes also use 0x158 bytes per slot, but without valid stats."""
    if not any(raw[:NX_STORED]):
        return None
    constant, sanity, _ = struct.unpack_from('<IHH', raw)
    if sanity:
        raise InvalidPokemon('Estructura no válida; vuelve a leer.')
    data = _decrypt(raw, NX_STORED, constant, constant)
    species = struct.unpack_from('<H', data, 8)[0]
    if species == 0:
        return None
    if species > max_species or data[0x20] > 24:
        raise InvalidPokemon('Datos fuera del juego.')
    tid, sid = struct.unpack_from('<2H', data, 0x0C)
    pid = struct.unpack_from('<I', data, 0x1C)[0]
    egg_met, met = struct.unpack_from('<2H', data, 0x120)
    result = _common(data, slot, struct.unpack_from('<I', data, 0x8C)[0])
    result.update(
        nickname=utf16_text(data[0x58:0x72]), nature=NATURES[data[0x20]],
        ability_id=struct.unpack_from('<H', data, 0x14)[0], moves=list(struct.unpack_from('<4H', data, 0x72)),
        move_pp=list(data[0x7A:0x7E]), move_pp_ups=list(data[0x7E:0x82]), ev=list(data[0x26:0x2C]),
        form=struct.unpack_from('<H', data, 0x24)[0], gender=(data[0x22] >> 2) & 3,
        shiny=(tid ^ sid ^ (pid & 0xFFFF) ^ (pid >> 16)) < 16, encryption_constant=constant,
        # Brilliant Diamond and Shining Pearl write 0xFFFF for "none".
        egg_location_id=egg_met % 0xFFFF, met_location_id=met % 0xFFFF,
        met_level=data[0x125] & 127, met_date=_date(data, 0x11C), origin_version=data[0xDE])
    if party:
        tail = crypt(raw[NX_STORED:NX_PARTY], constant)
        result.update(_party_stats(tail[0], struct.unpack_from('<H', data, 0x8A)[0], struct.unpack_from('<6H', tail, 2)))
    return result
