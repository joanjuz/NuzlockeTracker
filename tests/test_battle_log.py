"""«Combate» tab: battle records of each generation, both sides, and which moves were used."""
import json
import struct
import tempfile
import unittest
from pathlib import Path

from test_multigen import desmume, ds
from tracker.battle import BATTLE_START
from tracker.battle_3ds import (GEN6_FROM_STATS, GEN6_STRIDE, GEN7_RIVALS, GEN7_STRIDE, OPPONENT_USUM, OPPONENT_XY,
                                read_3ds_battle)
from tracker.battle_log import MISSES_TO_END, BattleLog
from tracker.battle_records import (GEN4_IDENTITY, GEN4_LENGTH, GEN5_LENGTH, GEN6_LENGTH, GEN7_LENGTH, decode_3ds, decode_gen4,
                                    decode_gen5)
from tracker.demo import DemoService
from tracker.multigen.games import GAMES
from tracker.multigen.readers import DesmumeReader

FIXTURE = Path(__file__).parent / 'fixtures' / 'battle_moon.json'


def record(key, moves, active=True, hp=100, species=25, **extra):
    return {'key': key, 'species_id': species, 'form': 0, 'level': 20, 'hp': hp, 'max_hp': 100, 'types': ['Normal'], 'stages': {},
            'active': active, 'moves': moves, **extra}


def sample(mine, rival):
    return {'verified': True, 'mine': mine, 'rival': rival}


class LogTests(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0
        self.log = BattleLog(lambda: self.now)

    def see(self, mine, rival):
        self.now += 1
        self.log.update(sample(mine, rival))
        return self.log.view()

    def test_a_drop_of_pp_is_a_used_move_and_the_rest_stays_hidden(self):
        mine = [record('a', [(1, 30, 30)], identity='a')]
        view = self.see(mine, [record(12, [(33, 35, 35), (45, 40, 40)])])
        self.assertEqual((view['rival'][0]['moves'], view['log']), ([], []))
        view = self.see(mine, [record(12, [(33, 34, 35), (45, 40, 40)])])
        self.assertEqual(view['rival'][0]['moves'], [{'id': 33, 'uses': 1}])
        view = self.see(mine, [record(12, [(33, 32, 35), (45, 40, 40)])])  # Pressure takes two: one use.
        self.assertEqual(view['rival'][0]['moves'], [{'id': 33, 'uses': 2}])
        self.assertNotIn('45', json.dumps(view))
        self.assertEqual([(line['number'], line['side'], line['move']) for line in view['log']], [(1, 'rival', 33), (2, 'rival', 33)])
        view = self.see(mine, [record(12, [(33, 35, 35), (45, 40, 40)])])  # An Ether is not a move.
        self.assertEqual(len(view['log']), 2)

    def test_nothing_hidden_about_the_rival_is_published(self):
        view = self.see([record('a', [(1, 30, 30)])], [record(12, [(33, 35, 35)], hp=1, ability_id=26)])
        self.assertEqual(set(view['rival'][0]), {'species_id', 'form', 'level', 'types', 'stages', 'hp_percent', 'moves'})
        self.assertEqual(view['rival'][0]['hp_percent'], 1)

    def test_moves_already_used_when_the_tracker_opens(self):
        view = self.see([record('a', [(1, 10, 30)])], [record(12, [(33, 30, 35), (45, 40, 40)])])
        self.assertEqual((view['rival'][0]['moves'], view['mine'][0]['moves'], view['log']),
                         ([{'id': 33, 'uses': 0}], [{'id': 1, 'pp': 10, 'uses': 0}], []))

    def test_switches_keep_what_each_one_has_shown(self):
        mine, bench = [record('a', [(1, 30, 30)])], [(9, 10, 10)]
        self.see(mine, [record(12, [(33, 35, 35)]), record(13, bench, False, species=9)])
        self.see(mine, [record(12, [(33, 34, 35)]), record(13, bench, False, species=9)])
        view = self.see(mine, [record(12, [(33, 34, 35)], False), record(13, bench, True, species=9)])
        self.assertEqual(([p['species_id'] for p in view['rival']], [p['moves'] for p in view['others']]), ([9], [[{'id': 33, 'uses': 1}]]))

    def test_the_bench_of_the_rival_is_not_revealed(self):
        view = self.see([record('a', [(1, 30, 30)])], [record(12, [(33, 35, 35)]), record(13, [(9, 10, 10)], False, species=9)])
        self.assertEqual(view['others'], [])

    def test_without_a_known_place_the_last_one_to_move_is_fighting(self):
        def rows(first, second):
            return [record('a', [(1, first, 30)], False), record('b', [(2, second, 30)], False)]
        foe = [record(0, [(33, 35, 35)], False)]
        self.assertEqual(self.see(rows(30, 30), foe)['mine'], [])
        self.assertEqual(self.see(rows(30, 29), foe)['mine'][0]['moves'][0]['id'], 2)
        self.assertEqual(self.see(rows(30, 29), foe)['mine'][0]['moves'][0]['id'], 2)
        self.assertEqual(self.see(rows(29, 29), foe)['mine'][0]['moves'][0]['id'], 1)

    def test_transform_is_not_a_used_move(self):
        mine = [record('a', [(1, 30, 30)])]
        self.see(mine, [record(132, [(144, 10, None)], species=132)])
        self.see(mine, [record(132, [(144, 9, None)], species=132)])
        view = self.see(mine, [record(777, [(5, 5, None), (6, 5, None)], transformed=True)])
        self.assertEqual((view['rival'][0]['moves'], view['others'], len(view['log'])), ([{'id': 144, 'uses': 1}], [], 1))

    def test_the_battle_ends_and_the_next_one_starts_clean(self):
        mine, foe = [record('a', [(1, 30, 30)])], [record(12, [(33, 35, 35)])]
        self.assertIsNone(self.log.view())
        self.see(mine, foe)
        self.see(mine, [record(12, [(33, 34, 35)])])
        for _ in range(MISSES_TO_END - 1):
            self.log.update(None)
        self.assertTrue(self.log.view()['open'], 'Una lectura perdida no termina el combate')
        self.log.update(None)
        self.assertEqual((self.log.view()['open'], len(self.log.view()['log'])), (False, 1))
        view = self.see(mine, foe)
        self.assertEqual((view['number'], view['open'], view['log']), (2, True, []))
        self.now += 60  # The emulator was closed meanwhile.
        self.assertEqual(self.see(mine, foe)['number'], 3)


def moves14(raw, at, moves):
    for slot, (move, pp, maximum) in enumerate(moves):
        struct.pack_into('<HBB', raw, at + 14 * slot, move, pp, maximum)


def gen5_record(species, hp, maximum, moves, types=(0, 0), level=12):
    raw = bytearray(GEN5_LENGTH)
    struct.pack_into('<3H', raw, 0x0C, species, maximum, hp)
    raw[0x18] = level
    raw[0xF8:0xFA] = bytes(types)
    raw[0xFC:0x103] = bytes([6] * 7)
    moves14(raw, 0x104, moves)
    return raw


def gen4_record(species, identity, hp, maximum, moves, types=(0, 0)):
    raw = bytearray(GEN4_LENGTH)
    struct.pack_into('<H', raw, 0, species)
    struct.pack_into('<4H', raw, 0x0C, *[m for m, _ in moves], *[0] * (4 - len(moves)))
    raw[0x18:0x20] = bytes([6] * 8)
    raw[0x24:0x26] = bytes(types)
    raw[0x2C:0x2C + len(moves)] = bytes(pp for _, pp in moves)
    raw[0x34] = 12
    struct.pack_into('<2I', raw, 0x4C, hp, maximum)
    struct.pack_into('<I', raw, GEN4_IDENTITY, identity)
    return raw


def threeds_record(generation, species, hp, maximum, moves, level=50, ability=5):
    raw = bytearray(GEN6_LENGTH if generation == 6 else GEN7_LENGTH)
    struct.pack_into('<3H', raw, 0, species, maximum, hp)
    struct.pack_into('<H', raw, 10, ability)
    raw[12] = level
    types, at = (0xF4, 0x10A) if generation == 6 else (0x1D8, 0x1F0)
    raw[types:types + 2] = bytes([10, 17])
    moves14(raw, at, moves)
    return raw


class RecordTests(unittest.TestCase):
    def test_real_ultra_moon_capture(self):
        for capture, fighting in zip(json.loads(FIXTURE.read_text(encoding='utf-8')), (False, True, True, True, False)):
            found = decode_3ds(bytes.fromhex(capture['raw_hex'])[:GEN7_LENGTH], 7)
            self.assertEqual(found is not None, fighting)
            if found:
                self.assertEqual((found['species_id'], found['types'], found['moves']),
                                 (282, ['Psíquico', 'Hada'], [(188, 10, 10), (585, 12, 15), (326, 20, 20), (548, 10, 10)]))

    def test_types_of_generation_4_have_one_more_index(self):
        self.assertEqual(decode_gen4(gen4_record(4, 1, 9, 9, [(1, 1)], (8, 10)))['types'], ['Acero', 'Fuego'])
        self.assertEqual(decode_gen5(gen5_record(4, 9, 9, [(1, 1, 1)], (8, 9)))['types'], ['Acero', 'Fuego'])

    def test_reused_memory_is_never_a_pokemon(self):
        good = gen4_record(4, 1, 9, 9, [(1, 1)])
        self.assertIsNotNone(decode_gen4(good))
        for at, raw in ((0, b'\0\0'), (0x18, b'\x60\x57\x2c\x02'), (0x24, b'\x70\x57'), (0x34, b'\x80'), (0x4C, b'\x0a'), (0x0E, b'\xff\xff')):
            broken = bytearray(good)
            broken[at:at + len(raw)] = raw
            self.assertIsNone(decode_gen4(broken), hex(at))
        for moves in ([(1, 5, 4)], [(9999, 1, 1)], [(0, 0, 0), (1, 1, 1)], []):
            self.assertIsNone(decode_gen5(gen5_record(4, 9, 9, moves)), moves)


class DesmumeBattleTests(unittest.TestCase):
    """Synthetic RAM with the places of the records seen in real battles of White 2 and Platinum."""
    AT = 0x230000

    def open(self, name):
        self.process, self.ram = desmume(name)
        self.reader = DesmumeReader(GAMES[name], self.process)

    def put(self, at, raw):
        self.process.memory[self.ram + at:self.ram + at + len(raw)] = raw

    def gen5(self, rival_pp=35, order=(0, 1), disguise=False):
        rows = [(0x1234ABCD, 0, 25, 5, 30, [(33, 35, 35)]), (0x55, 1, 150, 9, 30, [(45, 40, 40)]),
                (0x777, 12, 571, 40, 40, [(10, rival_pp, 35), (43, 30, 30)]), (0x888, 13, 9, 40, 40, [(55, 25, 25)])]
        address = lambda i: DesmumeReader.RAM + self.AT + i * 0x224 + 0x2C  # noqa: E731
        for i, (identity, number, species, hp, maximum, moves) in enumerate(rows):
            at = self.AT + i * 0x224
            block, person = DesmumeReader.RAM + at, self.AT + 0x4000 + i * 0x100
            self.put(at, struct.pack('<2s6x2I', b'DU', block - 0x224, block + 0x224) + bytes(4) + DesmumeReader.BATTLE_LABEL)
            raw = gen5_record(species, hp, maximum, moves)
            struct.pack_into('<2I', raw, 0, DesmumeReader.RAM + person,
                             DesmumeReader.RAM + self.AT + 0x4300 if disguise and number == 12 else 0)
            raw[0x19] = number
            self.put(at + 0x2C, raw)
            self.put(person, ds(5, species, identity, party=False))
        self.put(self.AT + len(rows) * 0x224, struct.pack('<2s6xI', b'DU', DesmumeReader.RAM + self.AT + (len(rows) - 1) * 0x224))
        team = [address(i) for i in order]
        self.put(self.AT - 0x100, struct.pack('<14I', *team, 0, 0, 0, 0, 2, address(2), address(3), 0, 0, 0, 0, 2))
        # The game keeps the original order without a count: it must not be used.
        self.put(self.AT - 0x40, struct.pack('<7I', address(1), address(0), 0, 0, 0, 0, 0))

    def test_generation_5_both_sides_and_who_is_in_the_field(self):
        self.open('Volt White 2')
        self.reader.party()
        self.assertIsNone(self.reader.battle)
        log = BattleLog()
        for changes in ({}, {'rival_pp': 34}, {'rival_pp': 34, 'order': (1, 0)}):
            self.gen5(**changes)
            self.reader.party()
            log.update(self.reader.battle)
        view = log.view()
        self.assertEqual([p['species_id'] for p in view['mine']], [150])
        self.assertEqual([(p['species_id'], p['moves']) for p in view['rival']], [(571, [{'id': 10, 'uses': 1}])])
        self.assertEqual(view['others'], [])

    def test_an_illusion_is_not_given_away(self):
        self.open('Volt White 2')
        self.gen5(disguise=True)
        self.reader.party()
        rival = self.reader.battle['rival'][0]
        self.assertEqual((rival['species_id'], rival['types']), (9, None))

    def gen4(self, rival_pp=35, hp=20):
        self.put(self.AT, gen4_record(25, 0x1234ABCD, hp, 30, [(33, 35)]) + gen4_record(399, 0x777, 17, 17, [(33, rival_pp)]))

    def test_generation_4_is_found_by_the_team_and_ends_with_it(self):
        for name in ('Pokémon Platinum', 'Pokémon Diamond', 'Pokémon HeartGold'):
            self.open(name)
            self.reader.FIELD_SEARCH_SECONDS = 0
            self.reader.party()
            self.assertIsNone(self.reader.battle)
            log = BattleLog()
            for pp in (35, 34):
                self.gen4(pp, hp=7)
                party = self.reader.party()
                log.update(self.reader.battle)
            self.assertEqual(party[0]['hp'], 20, 'El equipo guardado no cambia hasta que acaba el combate')
            view = log.view()
            self.assertEqual((view['mine'][0]['hp'], view['rival'][0]['species_id'], view['rival'][0]['moves']), (7, 399, [{'id': 33, 'uses': 1}]))
            # The game writes the team when the battle ends; the old records may still be there.
            self.put(0x250000, ds(4, hp=7))
            for _ in range(2):
                self.reader.party()
                self.assertIsNone(self.reader.battle)


class Memory:
    def __init__(self):
        self.parts = {}

    def read(self, address, length):
        out = bytearray(length)
        for at, raw in self.parts.items():
            for i in range(max(at, address), min(at + len(raw), address + length)):
                out[i - address] = raw[i - at]
        return bytes(out)


class ThreeDsTests(unittest.TestCase):
    MINE = [(585, 15, 15), (326, 20, 20)]
    PARTY = [{'encryption_constant': 1, 'moves': [585, 326, 0, 0]}, None]

    def memory(self, generation, start, stride, first, opponent, mine=MINE, facing=9):
        memory = Memory()
        memory.parts[start] = threeds_record(generation, 282, 50, 100, mine)
        for place, species in enumerate((6, 9)):
            memory.parts[start + (first + place) * stride] = threeds_record(generation, species, 80, 100, [(33, 34, 35)])
        memory.parts[opponent] = struct.pack('<H', facing)
        return memory

    def test_both_sides(self):
        stats = 0x8202000
        for generation, game, memory, at in (
                (7, 'Ultra Moon 1.0', self.memory(7, BATTLE_START, GEN7_STRIDE, GEN7_RIVALS, OPPONENT_USUM), None),
                (6, 'Pokémon X 1.0', self.memory(6, stats - GEN6_FROM_STATS, GEN6_STRIDE, 1, OPPONENT_XY), stats)):
            found = read_3ds_battle(memory, self.PARTY, game, at)
            self.assertFalse(found['verified'], generation)
            self.assertEqual([(p['species_id'], p['active'], p['types']) for p in found['rival']],
                             [(6, False, ['Agua', 'Hada']), (9, True, ['Agua', 'Hada'])])
            self.assertEqual(found['mine'][0]['identity'], 1)

    def test_nothing_is_shown_when_the_layout_is_not_the_expected_one(self):
        other = self.memory(7, BATTLE_START, GEN7_STRIDE, GEN7_RIVALS, OPPONENT_USUM, mine=[(1, 5, 5)])
        self.assertIsNone(read_3ds_battle(other, self.PARTY, 'Ultra Moon 1.0'))
        self.assertIsNone(read_3ds_battle(Memory(), self.PARTY, 'Ultra Moon 1.0'))
        self.assertIsNone(read_3ds_battle(Memory(), self.PARTY, 'Pokémon X 1.0', None))


class ServiceTests(unittest.TestCase):
    def test_names_are_added_and_nothing_is_written_to_disk(self):
        with tempfile.TemporaryDirectory() as folder:
            service = DemoService(Path(folder) / 'state.json')
            self.assertIsNone(service.snapshot()['battle'])
            service.scenario('battle')
            battle = service.snapshot()['battle']
            self.assertEqual((battle['rival'][0]['species'], [m['name'] for m in battle['rival'][0]['moves']]), ('Gyarados', ['Danza Dragón', 'Cascada']))
            self.assertEqual([p['species'] for p in battle['others']], ['Ampharos'], 'Snorlax no ha salido')
            service.flush_state(True)
            self.assertNotIn('battle', json.loads((Path(folder) / 'state.json').read_text(encoding='utf-8')))
            self.assertNotIn('battle', service.session_export())
            service.scenario('normal')
            self.assertIsNone(service.snapshot()['battle'])


if __name__ == '__main__':
    unittest.main()
