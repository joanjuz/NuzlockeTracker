"""Datos leídos del .nds del jugador, con ROM sintéticas: no se incluye ningún juego."""
import base64
import http.client
import json
import struct
import tempfile
import threading
import unittest
from pathlib import Path

from server import TrackerHTTPServer, make_handler
from tracker.backups import FILES as BACKUP_FILES
from tracker.multigen import rom_data
from tracker.multigen.rom_data import RomDataManager, narc, parse, unpack_arm9
from tracker.run_profiles import PRINCIPAL_FILE_PATTERNS
from tracker.service import TrackerService


def pack(files):
    offsets, body = [], b''
    for raw in files:
        offsets.append((len(body), len(body) + len(raw)))
        body += raw
    table = struct.pack('<4sII', b'BTAF', 12 + 8 * len(files), len(files)) + b''.join(struct.pack('<II', *o) for o in offsets)
    names = struct.pack('<4sIII', b'BTNF', 16, 4, 0x10000)
    return struct.pack('<4sHHIHH', b'NARC', 0xFFFE, 0x100, 0, 16, 3) + table + names + struct.pack('<4sI', b'GMIF', 8 + len(body)) + body


def person(size, types=(0, 0), stats=(45, 49, 50, 45, 65, 66), abilities=(65, 0, 34), forms=(0, 1)):
    raw = bytearray(size)
    raw[0:6] = bytes(stats)
    raw[6:8] = bytes(types)
    if size == rom_data._ROW4:
        raw[0x16:0x18] = bytes(abilities[:2])
    else:
        raw[0x18:0x1B] = bytes(abilities)
        struct.pack_into('<H', raw, 0x1C, forms[0])
        raw[0x20] = forms[1]
    return bytes(raw)


MAPS = 593
MAP_TABLE = 0xE601C


def platinum(shift=0, fairy=True):
    people = [person(0x2C) for _ in range(508)]
    people[7] = person(0x2C, (11, 11))                      # Squirtle: Water comes after the unused type 9
    people[35] = person(0x2C, (9, 9) if fairy else (0, 0))  # hacks turn type 9 into Fairy
    people[496] = person(0x2C, (14, 14), (50, 180, 20, 150, 180, 20))
    moves = [struct.pack('<HBBBBBBHb5x', 0, 0, 40, 0, 100, 35, 0, 0, 0) for _ in range(471)]
    moves[174] = struct.pack('<HBBBBBBHb5x', 0, 2, 0, 9, 0, 10, 0, 0, 0)
    moves[98] = struct.pack('<HBBBBBBHb5x', 0, 0, 40, 0, 100, 30, 0, 0, 1)
    tables = []
    for number in range(20):
        values = [0] * 106
        values[0] = 30
        for slot in range(12):
            values[1 + 2 * slot:3 + 2 * slot] = [2 + slot % 3, 396 if slot < 6 else 399]
        values[31:35] = [number + 1] * 4
        values[51] = 10
        for slot in range(5):
            values[52 + 2 * slot:54 + 2 * slot] = [30 << 8 | 20, 72]
        tables.append(struct.pack('<106I', *values))
    learned = [struct.pack('<3H', 33 | 1 << 9, 45 | 7 << 9, 0xFFFF) for _ in range(508)]
    learned[25] = struct.pack('<6H', 84 | 1 << 9, 98 | 13 << 9, 0 | 5 << 9, 45 | 120 << 9, 85 | 50 << 9, 0xFFFF)  # switched-off entries
    learned[496] = struct.pack('<3H', 100 | 20 << 9, 0xFFFF, 33 | 1 << 9)  # nothing after the end counts
    arm9 = bytearray(b'\xEE' * (MAP_TABLE + shift + MAPS * 24 + 500))
    for number in range(MAPS):
        row = bytearray(24)
        struct.pack_into('<H', row, 14, number if number < 20 else 0xFFFF)
        row[18] = 16 if number < 2 else 20 + number % 40
        at = MAP_TABLE + shift + number * 24
        arm9[at:at + 24] = row
    return {'personal': pack(people), 'moves': pack(moves), 'encounters': pack(tables), 'learnsets': pack(learned), 'arm9': bytes(arm9)}


def white2():
    people = [person(0x4C) for _ in range(709)]
    people[386] = person(0x4C, (13, 13), forms=(650, 2))
    people[650] = person(0x4C, (13, 13), (50, 180, 20, 150, 180, 20))
    moves = [struct.pack('<BBBBBBb29x', 9, 0, 1, 120, 101, 5, -1) for _ in range(560)]
    grass = b''.join(struct.pack('<HBB', 504 | 1 << 11, 2 + i % 3, 4 + i % 3) for i in range(12))
    season = bytes([20, 0, 0, 0, 0, 0, 0, 0]) + grass + bytes(24 * 4 + 20 * 4)
    summer = bytes([20, 0, 0, 0, 0, 0, 0, 0]) + struct.pack('<HBB', 506, 9, 9) * 12 + bytes(24 * 4 + 20 * 4)
    zones = bytearray(48 * 10)
    for zone in range(10):
        struct.pack_into('<H', zones, zone * 48 + 0x14, 0x0100 | (zone if zone < 4 else 0xFF))  # only the low byte counts
        zones[zone * 48 + 0x1A] = 14 + zone
    return {'personal': pack(people), 'moves': pack(moves), 'encounters': pack([season + summer] * 4),
            'zones': pack([bytes(zones)]),
            'learnsets': pack([struct.pack('<8H', 33, 1, 414, 65535, 98, 9, 65535, 65535)] * 709), 'arm9': b'\0' * 16}


def upload(parts):
    return {name: base64.b64encode(raw).decode() for name, raw in parts.items()}


class ParseTests(unittest.TestCase):
    def test_fourth_generation(self):
        found = parse('CPUE', platinum())
        self.assertEqual(found['species']['7:0'], [[45, 49, 50, 65, 66, 45], [10], [65, 65]])
        self.assertEqual(found['species']['35:0'][1], [rom_data.FAIRY])
        self.assertEqual(found['species']['386:1'][0], [50, 180, 20, 180, 20, 150])
        self.assertEqual(found['moves']['174'], [rom_data.FAIRY, 0, None, None, 10, 0])
        self.assertEqual(found['moves']['98'], [0, 1, 40, 100, 30, 1])
        # Two maps share the place: their Pokémon are joined.
        self.assertEqual(found['encounters']['16'], [['Caminando', [[396, 0, 2, 4], [399, 0, 2, 4]]],
                                                     ['Pokéradar', [[1, 0, 2, 4], [2, 0, 2, 4]]], ['Surf', [[72, 0, 20, 30]]]])
        self.assertEqual(found['warning'], '')

    def test_moves_by_level(self):
        found = parse('CPUE', platinum())
        self.assertEqual(found['learnsets']['25:0'], [84, 1, 98, 13, 85, 50])
        self.assertEqual(found['learnsets']['386:1'], [100, 20])
        self.assertNotIn('386:2', found['learnsets'], 'una forma igual no se repite')
        self.assertEqual(parse('IRDO', white2())['learnsets']['1:0'], [33, 1, 98, 9])

    def test_unreadable_moves_by_level_keep_the_rest(self):
        found = parse('CPUE', {**platinum(), 'learnsets': pack([struct.pack('<2H', 500, 0xFFFF)] * 508)})
        self.assertEqual(found['learnsets'], {})
        self.assertIn('movimientos por nivel', found['warning'])
        self.assertTrue(found['encounters'])

    def test_the_unused_type_is_left_alone_without_fairy(self):
        self.assertIsNone(parse('CPUE', platinum(fairy=False))['moves']['174'][0])

    def test_map_table_moved_in_another_language(self):
        for shift in (-0x1000, 0x7C):
            self.assertEqual(parse('CPUS', platinum(shift))['encounters'], parse('CPUE', platinum())['encounters'], shift)

    def test_unknown_map_table_keeps_the_rest(self):
        parts = platinum()
        parts['arm9'] = b'\xEE' * len(parts['arm9'])
        found = parse('CPUE', parts)
        self.assertEqual(found['encounters'], {})
        self.assertIn('rutas', found['warning'])
        self.assertEqual(len(found['moves']), 467)

    def test_fifth_generation_joins_seasons_and_reads_forms(self):
        found = parse('IRDO', white2())
        self.assertEqual(found['species']['386:1'], [[50, 180, 20, 180, 20, 150], [13], [65, 65, 34]])
        self.assertEqual(found['moves']['1'], [9, 1, 120, None, 5, -1])
        self.assertEqual(found['encounters']['14'], [['Caminando', [[504, 1, 2, 6], [506, 0, 9, 9]]]])
        self.assertEqual(sorted(found['encounters']), ['14', '15', '16', '17'])

    def test_heartgold_slots(self):
        raw = bytearray(196)
        raw[0], raw[2] = 25, 10
        raw[8:20] = bytes([2] * 11 + [4])
        struct.pack_into('<12H', raw, 20, *[16] * 12)
        struct.pack_into('<12H', raw, 68, *[163] * 12)
        struct.pack_into('<BBHBBH', raw, 120, 5, 9, 74, 6, 8, 74)
        found = rom_data._encounters({177: {0}}, [bytes(raw)], 'IPK', 493)
        self.assertEqual(found, {'177': [['Mañana', [[16, 0, 2, 4]]], ['Noche', [[163, 0, 2, 4]]], ['Golpe Roca', [[74, 0, 5, 9]]]]})

    def test_compressed_arm9(self):
        plain = b'head' + b'ABCDEFGH' * 3
        # Backwards: eight literals, then a copy of 16 bytes at distance 8.
        stream = bytes([0x00]) + b'HGFEDCBA' + bytes([0x80]) + struct.pack('>H', (16 - 3) << 12 | (8 - 3))
        body = b'head' + stream[::-1]
        packed = len(stream) + 8
        extra = len(plain) - len(body) - 8
        self.assertGreater(extra, 0)
        raw = body + struct.pack('<II', 8 << 24 | packed, extra)
        self.assertEqual(unpack_arm9(raw), plain)
        self.assertEqual(unpack_arm9(plain), plain, 'sin comprimir se deja igual')

    def test_damaged_files_are_rejected(self):
        for raw in (b'', b'NARC', b'x' * 200, pack([b'abc'])[:-2]):
            with self.assertRaises(ValueError):
                narc(raw)
        for name in ('personal', 'moves'):
            parts = platinum()
            parts[name] = pack([b'\0' * 44] * 600)
            if name == 'personal':
                with self.assertRaises(ValueError):
                    parse('CPUE', parts)
        parts = platinum()
        parts['moves'] = pack([b''] * 471)
        with self.assertRaises(ValueError):
            parse('CPUE', parts)


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.service = TrackerService(self.root / 'state.json')
        self.service.update(game='Renegade Platinum')

    def load(self, game='Renegade Platinum', code='CPUE', parts=None):
        self.service.load_rom_data(game, code, 'mi rom.nds', upload(platinum()) if parts is None else parts)

    def test_the_run_uses_the_rom_and_returns_to_the_reference(self):
        clefairy = {'species_id': 35, 'form': 0, 'moves': [174, 0, 0, 0]}
        before = self.service.refresh_template(clefairy)
        self.assertEqual(before['types'], ['Normal'])
        self.load()
        after = self.service.refresh_template(clefairy)
        self.assertEqual((after['types'], after['type_source'], after['base_stats_source']), (['Hada'], 'Tu ROM', 'Tu ROM'))
        self.assertEqual(after['base_stats'], {'HP': 45, 'ATK': 49, 'DEF': 50, 'SPA': 65, 'SPD': 66, 'SPE': 45})
        self.assertEqual((after['analysis_moves'][0]['type'], after['analysis_moves'][0]['pp']), ('Hada', 10))
        self.assertTrue(self.service.snapshot()['rom_data']['active'])
        self.service.remove_rom_data()
        self.assertEqual(self.service.refresh_template(clefairy), before)
        self.assertFalse((self.root / 'rom-data.json').exists())

    def test_other_games_do_not_use_it(self):
        self.load()
        for game in ('Pokémon Platinum', 'Ultra Moon 1.0'):
            self.assertFalse(self.service.rom_data.active(game))
            self.assertFalse(any('wild' in r for r in self.service.reference.wild(game, self.service.catalog)['routes']))

    def test_routes_show_the_wild_pokemon_of_the_rom(self):
        self.load()
        routes = {r['name']: r for r in self.service.reference.wild('Renegade Platinum', self.service.catalog)['routes']}
        self.assertEqual(routes['Ruta 201']['wild'][0], {'method': 'Caminando', 'pokemon': [
            {'species_id': 396, 'form': 0, 'name': 'Starly', 'min': 2, 'max': 4},
            {'species_id': 399, 'form': 0, 'name': 'Bidoof', 'min': 2, 'max': 4}]})
        self.assertFalse(any('wild' in r for r in self.service.reference.routes('Renegade Platinum')['routes']))

    def test_it_is_restored_and_a_damaged_file_is_ignored(self):
        self.load()
        path = self.root / 'rom-data.json'
        self.assertTrue(RomDataManager(path).active('Renegade Platinum'))
        wrong = json.loads(path.read_text(encoding='utf-8'))
        wrong['moves']['1'][0] = 99
        for text in ('{', '{}', '[]', json.dumps(wrong)):
            path.write_text(text, encoding='utf-8')
            broken = RomDataManager(path)
            self.assertFalse(broken.active('Renegade Platinum'), text[:20])
            self.assertTrue(broken.error)

    def test_a_failed_import_keeps_the_previous_data(self):
        self.load()
        saved = (self.root / 'rom-data.json').read_bytes()
        bad = upload(platinum())
        for game, code, parts in (('Renegade Platinum', 'IRDO', None), ('Ultra Moon 1.0', 'CPUE', None), ('Pokémon Sword', 'CPUE', None),
                                  ([], 'CPUE', None), ('Renegade Platinum', None, None), ('Renegade Platinum', 'CPUE', {}),
                                  ('Renegade Platinum', 'CPUE', {**bad, 'moves': '***'}), ('Renegade Platinum', 'CPUE', {**bad, 'moves': 5}),
                                  ('Renegade Platinum', 'CPUE', {**bad, 'personal': 'AAAA'})):
            with self.assertRaises(ValueError, msg=(game, code)):
                self.load(game, code, parts)
        self.assertEqual((self.root / 'rom-data.json').read_bytes(), saved)
        self.assertEqual([p.name for p in self.root.glob('rom-data*')], ['rom-data.json'])

    def test_data_saved_before_moves_by_level_is_still_valid(self):
        self.load()
        path = self.root / 'rom-data.json'
        old = json.loads(path.read_text(encoding='utf-8'))
        del old['learnsets']
        path.write_text(json.dumps(old), encoding='utf-8')
        manager = RomDataManager(path)
        self.assertTrue(manager.active('Renegade Platinum'))
        self.assertIsNone(manager.learnset(25, 0, 'Renegade Platinum'))

    def test_copies_and_deletion_include_the_file(self):
        self.assertTrue(BACKUP_FILES.fullmatch('rom-data.json'))
        self.assertIn('rom-data.json', PRINCIPAL_FILE_PATTERNS)

    def test_api(self):
        server = TrackerHTTPServer(('127.0.0.1', 0), make_handler(self.service, 'secreto'))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        port = server.server_address[1]

        def ask(method, path, body=None, token='secreto'):
            link = http.client.HTTPConnection('127.0.0.1', port, timeout=20)
            try:
                link.request(method, path, None if body is None else json.dumps(body),
                             {'Content-Type': 'application/json', 'X-Tracker-Token': token})
                answer = link.getresponse()
                return answer.status, json.loads(answer.read() or b'{}')
            finally:
                link.close()
        status, info = ask('GET', '/api/rom-data?game=Renegade%20Platinum')
        self.assertEqual((status, info['code'], info['loaded']), (200, 'CPU', False))
        self.assertEqual(set(info['files']), {'personal', 'moves', 'encounters', 'learnsets'})
        self.assertIsNone(ask('GET', '/api/rom-data?game=Ultra%20Moon%201.0')[1]['files'])
        body = {'game': 'Renegade Platinum', 'code': 'CPUE', 'file': 'r.nds', 'parts': upload(platinum())}
        # Refused before reading the body, so a large one could fail while it is being sent.
        self.assertEqual(ask('POST', '/api/rom-data/load', {}, token='otro')[0], 403)
        self.assertFalse(self.service.rom_data.active('Renegade Platinum'))
        status, info = ask('POST', '/api/rom-data/load', body)
        self.assertEqual((status, info['active'], info['counts']['moves']), (200, True, 467))
        self.assertTrue(any('wild' in r for r in ask('GET', '/api/routes')[1]['routes']))
        own = ask('GET', '/api/learnset?species=25&form=0&level=13')[1]
        self.assertEqual((own['from_rom'], own['source'], [m['id'] for m in own['moves']]), (True, 'Tu ROM', [98, 84]))
        partner = ask('GET', '/api/learnset?species=25&form=0&level=13&game=Renegade%20Platinum')[1]
        self.assertEqual((partner['from_rom'], partner['source']), (False, 'Referencia Platino'))
        # The partner's catalog never carries the data of the local ROM.
        self.assertFalse(any('wild' in r for r in ask('GET', '/api/routes?game=Renegade%20Platinum')[1]['routes']))
        self.assertEqual(ask('POST', '/api/rom-data/load', {**body, 'code': 'ADAE'})[0], 400)
        self.assertFalse(ask('POST', '/api/rom-data/remove', {'game': 'Renegade Platinum'})[1]['loaded'])


if __name__ == '__main__':
    unittest.main()
