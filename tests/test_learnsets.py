"""Moves learned by level: only up to the current level, with the data of each game."""
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from server import TrackerHTTPServer, make_handler
from tracker.learnsets import learned, reference
from tracker.multigen.games import GAMES as MULTIGEN
from tracker.profiles import PROFILES
from tracker.service import TrackerService


class LearnsetTests(unittest.TestCase):
    def test_only_the_current_level_and_the_previous_ones(self):
        row = [10, 1, 20, 8, 30, 9, 40, 0, 10, 15]
        self.assertEqual(learned(row, 8), [(20, 8), (10, 1), (40, 0)])
        self.assertEqual(learned(row, 9)[0], (30, 9))
        self.assertEqual(learned(row, 15), [(10, 15), (30, 9), (20, 8), (40, 0)], 'un movimiento repetido sale una vez')
        self.assertEqual(len(learned(row, None)), 4)
        self.assertEqual(learned([], 50), [])

    def test_every_game_has_a_list(self):
        for game in PROFILES:
            with self.subTest(game=game):
                row, source = reference(25, 0, game)
                self.assertTrue(row and len(row) % 2 == 0)
                self.assertTrue(source.startswith('Referencia '))
        self.assertEqual(set(MULTIGEN) - set(PROFILES), set())

    def test_each_game_and_form_has_its_own(self):
        self.assertNotEqual(reference(25, 0, 'Pokémon Platinum')[0], reference(25, 0, 'Ultra Moon 1.0')[0])
        self.assertNotEqual(reference(37, 1, 'Ultra Moon 1.0')[0], reference(37, 0, 'Ultra Moon 1.0')[0], 'Vulpix de Alola')
        self.assertEqual(reference(201, 5, 'Ultra Moon 1.0')[0], reference(201, 0, 'Ultra Moon 1.0')[0])
        self.assertIsNone(reference(808, 0, 'Ultra Moon 1.0'))
        self.assertIsNone(reference(25, 0, 'Otro juego'))


class LearnsetApiTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.service = TrackerService(Path(temp.name) / 'state.json')
        server = TrackerHTTPServer(('127.0.0.1', 0), make_handler(self.service, 'secreto'))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_address[1]

    def ask(self, query):
        link = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        try:
            link.request('GET', '/api/learnset?' + query)
            answer = link.getresponse()
            return answer.status, json.loads(answer.read())
        finally:
            link.close()

    def test_levels_and_names(self):
        status, found = self.ask('species=25&form=0&level=13')
        self.assertEqual((status, found['source'], found['from_rom']), (200, 'Referencia USUM', False))
        self.assertTrue(found['moves'])
        self.assertLessEqual(max(m['level'] for m in found['moves']), 13)
        self.assertTrue(all(m['name'] and m['type'] and m['category'] for m in found['moves']))
        self.assertGreater(len(self.ask('species=25&form=0')[1]['moves']), len(found['moves']))

    def test_wrong_queries(self):
        for query in ('', 'species=0&form=0', 'species=x&form=0', 'species=25', 'species=25&form=0&level=101', 'species=25&form=-1',
                      'species=²&form=0', 'species=25&form=0&game=' + 'a' * 41):
            with self.subTest(query=query):
                from urllib.parse import quote
                self.assertEqual(self.ask(quote(query, safe='=&'))[0], 400)
        self.assertEqual(self.ask('species=25&form=0&game=desconocido')[1]['moves'], [])


if __name__ == '__main__':
    unittest.main()
