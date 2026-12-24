"""What a rival showed in earlier battles, and the battle in progress for OBS."""
import json
import tempfile
import unittest
from pathlib import Path

from tracker.backups import FILES
from tracker.demo import DemoService
from tracker.overlay import OverlayManager
from tracker.rival_notes import MAX_BATTLES, RivalNotes


def mon(species, level=20, moves=(), form=0):
    return {'species_id': species, 'form': form, 'level': level, 'moves': [{'id': m, 'uses': 1} for m in moves]}


def view(number, *shown, others=()):
    return {'number': number, 'rival': list(shown), 'others': list(others)}


class NotesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'state-rivals.json'
        self.notes = RivalNotes(self.path)

    def seen(self, found):
        return found and {p['species_id']: p['moves'] for p in found['pokemon']}

    def test_the_second_battle_shows_what_was_seen_in_the_first(self):
        self.assertIsNone(self.notes.observe(view(1, mon(25))))
        self.assertIsNone(self.notes.observe(view(1, mon(9, moves=[55]), others=[mon(25, moves=[85, 98])])))
        found = self.notes.observe(view(2, mon(25)))
        self.assertEqual((self.seen(found), found['times']), ({9: [55], 25: [85, 98]}, 1))
        self.assertIsNone(self.notes.observe(view(3, mon(25, level=21))), 'Otro nivel es otro Pokémon')

    def test_it_survives_closing_the_tracker_in_the_middle(self):
        self.notes.observe(view(1, mon(25, moves=[85])))
        self.assertEqual(self.seen(RivalNotes(self.path).observe(view(1, mon(25)))), {25: [85]})

    def test_repeated_battles_are_joined_and_wild_ones_are_not_mixed(self):
        self.notes.observe(view(1, mon(9, moves=[55]), others=[mon(25, moves=[85])]))
        self.notes.observe(view(2, mon(25, moves=[98])))  # Alone: maybe a wild one.
        self.notes.observe(view(3, mon(9, moves=[56]), others=[mon(25, moves=[86]), mon(6, moves=[53])]))
        self.notes.close()
        saved = json.loads(self.path.read_text(encoding='utf-8'))['battles']
        self.assertEqual([(len(b['pokemon']), b['times']) for b in saved], [(1, 1), (3, 2)])
        self.assertEqual(self.seen(self.notes.observe(view(4, mon(9)))), {9: [55, 56], 25: [85, 86], 6: [53]})

    def test_a_battle_without_news_is_not_written(self):
        self.notes.observe(None)
        self.notes.observe(view(1, mon(25)))
        self.assertFalse(self.path.exists())

    def test_the_list_has_a_limit(self):
        for number in range(1, MAX_BATTLES + 5):
            self.notes.observe(view(number, mon(number, moves=[1])))
        self.assertEqual(len(RivalNotes(self.path).battles), MAX_BATTLES)

    def test_damaged_and_newer_files(self):
        for text in ('{', '[]', '{"schema_version":1}', '{"schema_version":1,"battles":[{"at":"x","times":1,"pokemon":[]}]}'):
            self.path.write_text(text, encoding='utf-8')
            notes = RivalNotes(self.path)
            self.assertEqual((notes.battles, self.path.exists()), ([], False), text)
            self.assertEqual(self.path.with_name(self.path.name + '.corrupt').read_text(encoding='utf-8'), text)
        self.path.write_text('{"schema_version":2,"battles":"x"}', encoding='utf-8')
        RivalNotes(self.path).observe(view(1, mon(25, moves=[85])))
        self.assertEqual(self.path.read_text(encoding='utf-8'), '{"schema_version":2,"battles":"x"}')

    def test_copies_include_the_file(self):
        self.assertIsNotNone(FILES.fullmatch('state-rivals.json'))
        self.assertIsNotNone(FILES.fullmatch('state-ultra-sun-rivals.json'))


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.service = DemoService(self.root / 'state.json')

    def test_the_tab_receives_names(self):
        self.service.scenario('battle')
        self.assertIsNone(self.service.snapshot()['battle']['earlier'])
        self.service.battle_log.open = False
        earlier = self.service.battle_scenario()['earlier']
        self.assertEqual({p['species']: [m['name'] for m in p['moves']] for p in earlier['pokemon']}['Gyarados'], ['Danza Dragón', 'Cascada'])

    def test_obs_receives_only_what_was_shown_and_nothing_outside_a_battle(self):
        overlay = OverlayManager(self.service, self.root, self.root / 'layout')
        self.assertIsNone(overlay.public_state()['battle'])
        self.service.scenario('battle')
        battle = overlay.public_state()['battle']
        self.assertEqual([(p['name'], [m['name'] for m in p['moves']]) for p in battle['rival']], [('Gyarados', ['Danza Dragón', 'Cascada'])])
        self.assertEqual(set(battle['mine'][0]), {'name', 'level', 'types', 'hp_percent', 'image_rev', 'moves'})
        self.assertEqual(len(battle['mine'][0]['moves']), 2, 'Los movimientos propios sin usar no salen en directo')
        self.assertEqual(battle['mine'][0]['name'], self.service.snapshot()['party'][2]['nickname'])
        rev = battle['rival'][0]['image_rev']
        self.assertEqual(overlay.graveyard_entry_for(rev)['species_id'], 130)
        self.service.state['battle']['open'] = False
        self.assertEqual((overlay.public_state()['battle'], overlay.graveyard_entry_for(rev)), (None, None))


if __name__ == '__main__':
    unittest.main()
