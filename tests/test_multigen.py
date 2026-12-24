"""DS and Switch readers with synthetic Pokémon: no real game or save data."""
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from companion.room_links import VERSIONS, family, routes as linked_routes
from tracker.api.commands import validate_command
from tracker.multigen import reference
from tracker.multigen.games import GAMES, compatible, title_hint
from tracker.multigen.readers import DesmumeReader, RyujinxReader, UnityReader
from tracker.multigen.structures import (DS_PARTY, DS_STORED, GEN4_CHARACTERS, NX_PARTY, NX_STORED, InvalidPokemon,
                                         decode_ds, decode_pk8)
from tracker.catalog import Catalog
from tracker.pokemon import PERMUTATIONS, crypt
from tracker.process_memory import DiscoveryError, game_hint_from_title
from tracker.profiles import PROFILES
from tracker.reference import ReferenceData
from tracker.service import TrackerService


def seal(plain, size, key, seed=None):
    """Inverse of the decoder: checksum, block shuffle and encryption."""
    body = plain[8:size]
    checksum = sum(struct.unpack('<%dH' % (len(body) // 2), body)) & 0xFFFF
    block = len(body) // 4
    order = PERMUTATIONS[((key >> 13) & 31) % 24]
    shuffled = b''.join(body[k * block:(k + 1) * block] for k in order)
    return struct.pack('<IHH', key, 0, checksum) + crypt(shuffled, checksum if seed is None else seed)


def ds(generation, species=25, pid=0x1234ABCD, hp=20, party=True, pp=()):
    data = bytearray(DS_STORED)
    struct.pack_into('<4H', data, 8, species, 0, 111, 222)
    data[0x15] = 9
    struct.pack_into('<4H', data, 0x28, 33, 45, 0, 0)
    data[0x30:0x30 + len(pp)] = bytes(pp)
    struct.pack_into('<I', data, 0x38, sum(v << (5 * i) for i, v in enumerate((1, 2, 3, 4, 5, 6))))
    data[0x41] = 3
    if generation == 4:
        codes = {c: n for n, c in GEN4_CHARACTERS.items()}
        name = [codes[c] for c in 'Ñandú'] + [0xFFFF]
        struct.pack_into('<H', data, 0x46, 16)
    else:
        name = [ord(c) for c in 'Ñandú'] + [0xFFFF]
        struct.pack_into('<H', data, 0x80, 16)
    struct.pack_into('<%dH' % len(name), data, 0x48, *name)
    data[0x5F] = 12 if generation == 4 else 23
    data[0x84] = 5
    raw = seal(bytes(data), DS_STORED, pid)
    if party:
        tail = bytearray(DS_PARTY[generation] - DS_STORED)
        tail[4] = 12
        struct.pack_into('<7H', tail, 6, hp, 30, 11, 12, 13, 14, 15)
        raw += crypt(bytes(tail), pid)
    return raw


def pk8(species=816, constant=0xABCD1234, hp=20, egg=0, moves=((1, 0),)):
    data = bytearray(NX_STORED)
    struct.pack_into('<4H', data, 8, species, 0, 111, 222)
    struct.pack_into('<H', data, 0x14, 67)
    data[0x20] = 4
    data[0x58:0x62] = 'Ñandú'.encode('utf-16-le')
    for i, (move, pp) in enumerate(moves):
        struct.pack_into('<H', data, 0x72 + 2 * i, move)
        data[0x7A + i] = pp
    struct.pack_into('<H', data, 0x8A, hp)
    data[0xDE] = 44
    struct.pack_into('<2H', data, 0x120, egg, 12)
    data[0x125] = 5
    tail = bytearray(NX_PARTY - NX_STORED)
    tail[0] = 11
    struct.pack_into('<6H', tail, 2, 30, 11, 12, 13, 14, 15)
    return seal(bytes(data), NX_STORED, constant, constant) + crypt(bytes(tail), constant)


class FakeProcess:
    pid, name = 1, 'emulador'

    def __init__(self, start, memory, images=False):
        self.start, self.memory, self.images, self.open = start, memory, images, True

    def regions(self, images=False):
        yield 0x1000, 0x800000
        if images or not self.images:
            yield self.start, len(self.memory)

    def read(self, address, length):
        at = address - self.start
        if at < 0 or at + length > len(self.memory):
            raise DiscoveryError('fuera de rango')
        return bytes(self.memory[at:at + length])

    def alive(self):
        return self.open

    def close(self):
        self.open = False


def desmume(name, party_at=0x250000):
    """DS RAM at an odd place of the executable, with a header copy before it."""
    game = GAMES[name]
    lead = 0x12340
    memory = bytearray(lead + 0x400000 + 0x100)
    memory[0x100:0x10F] = b'POKEMON W2\0\0' + game.code.encode()
    ram = lead
    memory[ram + 0x3FFE00:ram + 0x3FFE0F] = b'POKEMON W2\0\0' + game.code.encode()
    for offset in DesmumeReader.CHIP_IDS:
        memory[ram + offset:ram + offset + 4] = b'\xc2\x7f\0\0'
    size = DS_PARTY[game.generation]

    def put_party(at, members):
        struct.pack_into('<2I', memory, ram + at - 8, 6, len(members))
        for i, member in enumerate(members):
            memory[ram + at + i * size:ram + at + i * size + len(member)] = member
    put_party(0x100008, [ds(game.generation, 1, 77)])  # A rival: same structure, but...
    rival_boxes = 0x100008 + game.layout.boxes_from_party
    memory[ram + rival_boxes:ram + rival_boxes + 0x1000] = b'\x5a' * 0x1000  # ...no boxes beside it.
    put_party(party_at, [ds(game.generation), ds(game.generation, 150, 0x55, hp=0)])
    boxes = party_at + game.layout.boxes_from_party
    last = ram + boxes + (game.boxes - 1) * game.layout.box_stride + 29 * DS_STORED
    memory[last:last + DS_STORED] = ds(game.generation, 7, 0x99, party=False)
    return FakeProcess(0x500000000, memory, images=True), ram


class StructureTests(unittest.TestCase):
    def test_every_block_order_is_decoded(self):
        for order in range(24):
            for generation in (4, 5):
                mon = decode_ds(ds(generation, pid=(order << 13) | 5), 1, generation)
                self.assertEqual((mon['species_id'], mon['nickname'], mon['iv'], mon['moves']),
                                 (25, 'Ñandú', [1, 2, 3, 4, 5, 6], [33, 45, 0, 0]))
                self.assertEqual((mon['level'], mon['hp'], mon['max_hp'], mon['met_location_id']), (12, 20, 30, 16))
            mon = decode_pk8(pk8(constant=(order << 13) | 5), 1)
            self.assertEqual((mon['species_id'], mon['nickname'], mon['level'], mon['hp'], mon['met_location_id']),
                             (816, 'Ñandú', 11, 20, 12))

    def test_corrupt_or_out_of_range_data_is_rejected(self):
        for decode, raw in ((lambda r: decode_ds(r, 1, 5), ds(5)), (lambda r: decode_pk8(r, 1), pk8())):
            for at in (6, 9, 100):
                damaged = bytearray(raw)
                damaged[at] ^= 1
                with self.assertRaises(InvalidPokemon):
                    decode(bytes(damaged))
        with self.assertRaises(InvalidPokemon):
            decode_ds(ds(4, 494), 1, 4)
        with self.assertRaises(InvalidPokemon):
            decode_pk8(pk8(899), 1)
        with self.assertRaises(InvalidPokemon):
            decode_ds(ds(5, hp=31), 1, 5)

    def test_no_egg_marker(self):
        self.assertEqual([decode_pk8(pk8(egg=n), 1)['egg_location_id'] for n in (0, 0xFFFF, 60002)], [0, 0, 60002])

    def test_empty_slots(self):
        self.assertIsNone(decode_ds(bytes(DS_STORED), 1, 4))
        self.assertIsNone(decode_ds(seal(bytes(DS_STORED), DS_STORED, 0), 1, 5))
        self.assertIsNone(decode_pk8(bytes(NX_PARTY), 1))


class ReaderTests(unittest.TestCase):
    def test_every_ds_layout_finds_the_players_party_and_last_box(self):
        for name, game in GAMES.items():
            if game.family != 'ds':
                continue
            with self.subTest(name):
                process, _ = desmume(name)
                reader = DesmumeReader(game, process)
                self.assertEqual([p and p['species_id'] for p in reader.party()], [25, 150, None, None, None, None])
                self.assertEqual(reader.box(game.boxes)[0][29]['species_id'], 7)
                with self.assertRaises(ValueError):
                    reader.box(game.boxes + 1)

    def test_party_is_found_again_after_it_moves(self):
        process, ram = desmume('Pokémon Platinum')
        reader = DesmumeReader(GAMES['Pokémon Platinum'], process)
        moved, _ = desmume('Pokémon Platinum', party_at=0x260100)
        process.memory[:] = moved.memory
        self.assertEqual(reader.party()[0]['species_id'], 25)

    def test_another_game_is_named(self):
        process, _ = desmume('Volt White 2')
        with self.assertRaisesRegex(ValueError, 'Pokémon White 2'):
            DesmumeReader(GAMES['Pokémon Platinum'], process)

    def test_ryujinx(self):
        party, boxes = 0x100, 0x1000
        memory = bytearray(boxes + 32 * 30 * NX_PARTY)
        memory[party:party + NX_PARTY] = pk8()
        memory[party + 6 * NX_PARTY] = 1
        memory[-NX_PARTY:] = pk8(25)
        with patch.multiple(RyujinxReader, PARTY=party, BOXES=boxes, MIN_HEAP=1):
            reader = RyujinxReader(GAMES['Pokémon Sword'], FakeProcess(0x9000000, memory))
            self.assertEqual(reader.party()[0]['species_id'], 816)
            self.assertEqual(reader.box(32)[0][29]['species_id'], 25)
            memory[party + 6 * NX_PARTY] = 0
            with self.assertRaises(DiscoveryError):
                RyujinxReader(GAMES['Pokémon Sword'], FakeProcess(0x9000000, memory))


def unity(name='Brilliant Diamond', save_class=b'PlayerWork', battle=(), team=None):
    """The chain of objects of the save, mapped as Ryujinx does."""
    game, first = GAMES[name], UnityReader.FIRST_MODULE
    memory = bytearray(0x5400000)
    cursor = [first + 0x5000000]

    def new(size):
        at = cursor[0]
        cursor[0] = at + (size + 15 & ~15)
        return at

    def put(address, *values):
        struct.pack_into(f'<{len(values)}Q', memory, address - first, *values)

    def data(address, raw):
        memory[address - first:address - first + len(raw)] = raw
    classes = {}

    def thing(kind, size):
        if kind not in classes:
            text, classes[kind] = new(40), new(0xC0)
            data(text, kind + b'\0')
            put(classes[kind] + 0x10, text)
        at = new(size)
        put(at, classes[kind])
        return at

    def array(kind, items):
        at = thing(kind + b'[]', 0x20 + 8 * len(items))
        put(at + 0x18, len(items), *items)
        return at

    def raw(content):
        at = thing(b'Byte[]', 0x20 + len(content))
        data(at + 0x20, content)
        return at
    team = (team or [pk8(393), pk8(133, 7)]) + [bytes(NX_PARTY)] * 5
    team = team[:6]
    members = []
    for mon in team:
        at = thing(b'PokemonParam', 0x30)
        put(at + 0x10, raw(mon[:NX_STORED]), raw(mon[NX_STORED:]))
        members.append(at)
    party = thing(b'PokeParty', 0x20)
    put(party + 0x10, array(b'PokemonParam', members))
    empty = raw(bytes(NX_PARTY))
    trays = [array(b'SerializedPokemonFull', [empty] * 30) for _ in range(39)]
    trays.append(array(b'SerializedPokemonFull', [empty] * 29 + [raw(pk8(25, 9))]))
    save = thing(save_class, 0x900)
    put(save + UnityReader.PARTY_FIELD, party)
    put(save + UnityReader.BOXES_FIELD, array(b'SaveBoxTrayData', trays))
    statics, holder = new(0x20), new(0xC0)
    put(statics + 0x10, save)
    put(holder + 0xB8, statics)
    put(UnityReader.MAIN + game.save_pointer, holder)
    if battle:
        fighters = [0] * 30
        for index, mon, maximum, hp, *slots in battle:
            source, core, fighters[index] = thing(b'PokemonParam', 0x30), thing(b'CORE_PARAM', 0x40), thing(b'BTL_POKEPARAM', 0x30)
            put(source + 0x10, raw(mon[:NX_STORED]), raw(mon[NX_STORED:]))
            put(core + 0x10, source)
            data(core + 0x20, struct.pack('<4H', 1, 0, maximum, hp))
            put(fighters[index] + 0x10, core)
            if slots:  # A list of four, each with the move one object further.
                chain = []
                for move, pp, most in [*slots[0], (0, 0, 0), (0, 0, 0), (0, 0, 0)][:4]:
                    outer, inner = thing(b'SLOT', 0x30), thing(b'MOVE', 0x30)
                    data(inner + 0x10, struct.pack('<I2B', move, pp, most))
                    put(outer + 0x10, inner)
                    chain.append(outer)
                put(core + 0x28, array(b'SLOT', chain))
        group, side = thing(b'POKECON', 0x40), thing(b'BattleEnv', 0x40)
        module, process = thing(b'MainModule', 0x140), thing(b'BattleProc', 0x40)
        put(group + 0x20, array(b'BTL_POKEPARAM', fighters))
        put(side + 0x10, group)
        put(module + 0x108, side)
        put(process + 0x20, module)
        single, running = new(0x20), new(0xC0)
        put(single, process)
        put(running + 0xB8, single)
        put(UnityReader.MAIN + game.battle_pointer, running)
    return FakeProcess(0x3b700000000 + first, memory)


class UnityReaderTests(unittest.TestCase):
    def test_party_and_forty_boxes(self):
        for name in ('Brilliant Diamond', 'Shining Pearl'):
            reader = UnityReader(GAMES[name], unity(name))
            self.assertEqual([p and p['species_id'] for p in reader.party()], [393, 133, None, None, None, None])
            self.assertEqual(reader.box(40)[0][29]['species_id'], 25)
            self.assertEqual(reader.box(1), ([None] * 30, 0))

    def test_battle_hp(self):
        foe = pk8(29, 0x99)
        reader = UnityReader(GAMES['Brilliant Diamond'], unity(battle=[(0, pk8(393), 30, 4), (12, foe, 20, 13)]))
        self.assertEqual(([p['hp'] for p in reader.party() if p], reader.in_battle), ([4, 20], True))
        reader = UnityReader(GAMES['Brilliant Diamond'], unity())
        self.assertEqual(([p['hp'] for p in reader.party() if p], reader.in_battle), ([20, 20], False))

    def test_another_version_or_game_gives_an_error(self):
        with self.assertRaises(DiscoveryError):
            UnityReader(GAMES['Brilliant Diamond'], unity(save_class=b'OtherWork'))
        with self.assertRaises(DiscoveryError):
            UnityReader(GAMES['Shining Pearl'], unity('Brilliant Diamond'))


class BattleTests(unittest.TestCase):
    AT = 0x230000

    def battle(self, foe=0x777, hp=5):
        """Two of the player's records, the foe's, and the copy that runs ahead."""
        rows = [(0x1234ABCD, 0, hp), (0x55, 1, 9), (foe, 12, 40), (0x1234ABCD, 0, 1)]
        for i, (identity, number, value) in enumerate(rows):
            at = self.AT + i * 0x224
            block = DesmumeReader.RAM + at
            person = self.AT + 0x4000 + i * 0x10
            head = struct.pack('<2s6x2I', b'DU', block - 0x224, block + 0x224) + bytes(4) + DesmumeReader.BATTLE_LABEL
            self.put(at, head)
            self.put(at + 0x2C, struct.pack('<I', DesmumeReader.RAM + person))
            self.put(at + 0x3A, struct.pack('<2H', 30 if number < 6 else 40, value))
            self.put(at + 0x45, bytes([number]))
            self.put(person, struct.pack('<I', identity))
        self.put(self.AT + len(rows) * 0x224, struct.pack('<2s6xI', b'DU', DesmumeReader.RAM + self.AT + (len(rows) - 1) * 0x224))

    def put(self, at, raw):
        self.process.memory[self.ram + at:self.ram + at + len(raw)] = raw

    def setUp(self):
        self.process, self.ram = desmume('Volt White 2')
        self.reader = DesmumeReader(GAMES['Volt White 2'], self.process)

    def hp(self):
        return [p['hp'] for p in self.reader.party() if p], self.reader.in_battle

    def test_battle_hp_until_the_party_is_updated(self):
        self.assertEqual(self.hp(), ([20, 0], False))
        self.battle()
        self.assertEqual(self.hp(), ([5, 9], True))
        self.battle(hp=0)
        self.assertEqual(self.hp(), ([0, 9], True))
        # The battle ends: the party is written and the old records are ignored.
        self.put(0x250000, ds(5, hp=30))
        self.assertEqual(self.hp(), ([30, 0], False))
        self.assertEqual(self.hp(), ([30, 0], False))
        self.battle(foe=0x888, hp=3)
        self.assertEqual(self.hp(), ([3, 9], True))

    def test_freed_records_are_ignored(self):
        self.battle()
        for i in range(4):
            self.put(self.AT + i * 0x224, b'RF')
        self.assertEqual(self.hp(), ([20, 0], False))


class SwordBattleTests(unittest.TestCase):
    PARTY, BOXES, AREA = 0x100, 0x1000, 0x600000

    def test_the_copy_that_follows_the_screen_is_used(self):
        memory = bytearray(0x900000)
        mon = pk8()
        memory[self.PARTY:self.PARTY + NX_PARTY] = mon
        memory[self.PARTY + 6 * NX_PARTY] = 1

        def table(at, hp):
            for index, identity, value in ((0, 0xABCD1234, hp), (12, 0x99, 33)):
                record = struct.pack('<2I6HBB', identity, 5, 816, 40 if index else 30, value, 0, 0, 67, 11, index)
                start = at + index * RyujinxReader.BATTLE_STRIDE
                memory[start:start + len(record)] = record
        with patch.multiple(RyujinxReader, PARTY=self.PARTY, BOXES=self.BOXES, MIN_HEAP=1, BATTLE=0x500000,
                            BATTLE_AREA=(self.AREA, self.AREA + 0x200000), BATTLE_SEARCH_SECONDS=0):
            reader = RyujinxReader(GAMES['Pokémon Sword'], FakeProcess(0x9000000, memory))
            self.assertEqual((reader.party()[0]['hp'], reader.in_battle), (20, False))
            table(self.AREA + 0x1230, 4)
            table(self.AREA + 0x1230 + 0x18910, 9)
            self.assertEqual((reader.party()[0]['hp'], reader.in_battle), (9, True))
            table(self.AREA + 0x1230 + 0x18910, 4)
            self.assertEqual(reader.party()[0]['hp'], 4)
            memory[self.PARTY:self.PARTY + NX_PARTY] = pk8(hp=30)  # Over, and healed.
            self.assertEqual((reader.party()[0]['hp'], reader.in_battle), (30, False))


class TitleTests(unittest.TestCase):
    def test_window_titles(self):
        cases = {'DeSmuME 0.9.13 x64 SSE2 | Pokémon White Version 2': 'Pokémon White 2',
                 'DeSmuME 0.9.13 x64 SSE2 | Pokémon Black Version': 'Pokémon Black',
                 'DeSmuME 0.9.13 x64 SSE2 | Pokémon Edición Platino': 'Pokémon Platinum',
                 'DeSmuME 0.9.13 x64 SSE2 | Paused': None,
                 'Ryujinx 1.4.0 - Pokémon Sword v1.3.2 (0100ABF008968000) (64-bit)': 'Pokémon Sword',
                 'Ryujinx 1.4.0\n\nv1.3.0\n(0100000011D90000) (64-bit)': 'Brilliant Diamond',
                 'Ryujinx 1.4.0': None}
        for title, game in cases.items():
            self.assertEqual(game_hint_from_title(title), game, title)
        self.assertIsNone(title_hint('pokemon white version'))

    def test_a_hack_looks_like_its_base_game(self):
        self.assertTrue(compatible('Volt White 2', 'Pokémon White 2'))
        self.assertTrue(compatible('Volt White 2', None))
        self.assertFalse(compatible('Volt White 2', 'Pokémon White'))
        self.assertFalse(compatible('Pokémon Sword', 'Pokémon Shield'))
        self.assertFalse(compatible('Ultra Moon 1.0', 'Pokémon White 2'))


class ReferenceTests(unittest.TestCase):
    def test_types_belong_to_the_generation(self):
        data = ReferenceData()
        for game, expected in (('Pokémon Platinum', ['Normal']), ('Pokémon White 2', ['Normal']), ('Pokémon Sword', ['Hada'])):
            data.game_provider = lambda game=game: game
            self.assertEqual(data.pokemon_types(35, 0), expected)
            self.assertNotIn('USUM', data.types_label())

    def test_types_are_right_in_every_game(self):
        # One species for each type after the slot that the DS games leave unused.
        expected = {1: ['Planta', 'Veneno'], 4: ['Fuego'], 7: ['Agua'], 25: ['Eléctrico'], 63: ['Psíquico'],
                    81: ['Eléctrico', 'Acero'], 147: ['Dragón'], 197: ['Siniestro'], 471: ['Hielo'], 92: ['Fantasma', 'Veneno']}
        data = ReferenceData()
        for game in GAMES:
            data.game_provider = lambda game=game: game
            for species, types in expected.items():
                with self.subTest(game=game, species=species):
                    self.assertEqual(data.pokemon_types(species, 0), types)

    def test_places_and_routes(self):
        self.assertEqual(reference.location_name(16, 12), 'Ruta 201')
        self.assertTrue(reference.location_name(12, 44).startswith('Ruta 1'))
        self.assertIsNone(reference.location_name(12, 30))
        self.assertEqual(reference.location_name(354, 48), 'Ruta 201')
        towns = [r for r in reference.routes(GAMES['Shining Pearl'])['routes'] if r['name'] == 'Pueblo Hojaverde']
        self.assertEqual([425 in r['ids'] for r in towns], [True])
        for name, game in GAMES.items():
            entries = ReferenceData().routes(name)['routes']
            self.assertGreater(len(entries), 60)
            self.assertEqual(len({i for r in entries for i in r['ids']}), sum(len(r['ids']) for r in entries))
            self.assertEqual(len({r['id'] for r in entries}), len(entries))
            self.assertLessEqual(len(entries), 200)  # Soul Link limit
            self.assertIn(family(name), VERSIONS)
            self.assertEqual(set(linked_routes(name).values()), {r['id'] for r in entries})
            self.assertEqual(ReferenceData().routes(name)['region'], game.region)

    def test_moves_after_gen7(self):
        self.assertEqual(ReferenceData().move(744, Catalog())['id'], 744)


class ServiceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def service(self, name):
        process, _ = desmume(name)
        process.metadata = None
        service = TrackerService(self.root / 'state.json')
        self.addCleanup(service.close_reader)
        service.config = {'game': name, 'mode': 'memory', 'pid': None, 'port': 24689}
        for target in (patch('tracker.service.connection.list_emulator_instances', return_value=[]),
                       patch('tracker.service.connection.open_reader', lambda *_: DesmumeReader(GAMES[name], process))):
            target.start()
            self.addCleanup(target.stop)
        return service

    def test_party_boxes_and_history_belong_to_the_game(self):
        service = self.service('Volt White 2')
        service.connect()
        service.poll()
        state = service.snapshot()
        self.assertEqual((state['game'], state['stale'], state['box_verified'], len(state['boxes'])),
                         ('Volt White 2', False, True, 24))
        self.assertEqual(state['party'][0]['type_source'], 'Referencia Negro 2/Blanco 2')
        self.assertEqual(state['party'][0]['nickname'], 'Ñandú')
        self.assertEqual(len(state['progress']['deaths']), 1)
        validate_command(service, {'action': 'box', 'number': 24})
        with self.assertRaises(ValueError):
            validate_command(service, {'action': 'box', 'number': 25})

    def test_a_short_gap_keeps_the_last_reading(self):
        service = self.service('Volt White 2')
        service.connect()
        service.poll()
        with patch.object(service.reader, 'party', side_effect=ValueError('sin datos')):
            service.poll()
            self.assertFalse(service.snapshot()['stale'])
            service.reader.last_good -= 60
            with self.assertRaisesRegex(ValueError, 'sin datos'):
                service.poll()

    def test_failing_to_open_the_history_never_mixes_two_games(self):
        service = self.service('Volt White 2')
        before = service.progress
        with patch.object(service, 'open_progress', side_effect=OSError('bloqueado')), self.assertRaises(OSError):
            service.connect()
        self.assertEqual((service.profile.name, service.snapshot()['game']), ('Ultra Moon 1.0', 'Ultra Moon 1.0'))
        self.assertIs(service.progress, before)
        service.connect()
        self.assertEqual((service.profile.name, service.snapshot()['game']), ('Volt White 2', 'Volt White 2'))
        self.assertIsNot(service.progress, before)

    def test_each_game_has_its_own_files_and_gdb_is_3ds_only(self):
        suffixes = [TrackerService.progress_suffix(name) for name in PROFILES]
        self.assertEqual(len(set(suffixes)), len(PROFILES))
        service = self.service('Pokémon Platinum')
        service.config['mode'] = 'gdb'
        with self.assertRaisesRegex(ValueError, '3DS'):
            service.connect()


if __name__ == '__main__':
    unittest.main()
