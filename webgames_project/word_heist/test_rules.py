from django.test import SimpleTestCase

from .dominion import dominion_map
from .rules import coordinate, destinations, normalize


class RulesTests(SimpleTestCase):
    def test_dominion_accumulates_both_clans_at_the_same_crown(self):
        config = {
            "width": 10, "height": 10,
            "treasures": [[0, 5], [2, 7], [4, 4], [7, 3], [9, 2]],
        }
        result = dominion_map(config, 2, [(0, 5, 0), (0, 5, 1), (4, 4, 0)])
        self.assertEqual([(clan["crowns"], clan["influence"]) for clan in result["scores"]], [(2, 20), (1, 10)])
        self.assertEqual(result["crowns"][0], {
            "coordinate": "F1", "row": 0, "column": 5, "ravens": 1, "foxes": 1,
        })
        self.assertEqual(len(result["tiles"]), 100)
        self.assertEqual(result["tiles"][5], {"crown": True, "ravens": 50, "foxes": 50})
        self.assertEqual(result["tiles"][6], {"crown": False, "ravens": 38, "foxes": 38})
        self.assertEqual(result["tiles"][0], {"crown": False, "ravens": 0, "foxes": 0})

    def test_coordinates(self):
        self.assertEqual(coordinate((0, 0)), "A1")
        self.assertEqual(coordinate((9, 9)), "J10")
        self.assertEqual(coordinate((1, 26)), "AA2")

    def test_move_stays_in_bounds_and_on_one_axis(self):
        self.assertEqual(destinations((0, 1), 2, 4, 3), {
            (1, 1): ("South", 1), (2, 1): ("South", 2),
            (0, 0): ("West", 1), (0, 2): ("East", 1), (0, 3): ("East", 2),
        })

    def test_answers_normalize_case_and_whitespace_not_spelling(self):
        self.assertEqual(normalize("  A  Loaf OF bread "), "a loaf of bread")
        self.assertNotEqual(normalize("loav"), normalize("loaf"))
