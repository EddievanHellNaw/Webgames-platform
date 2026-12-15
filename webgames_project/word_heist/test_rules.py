from django.test import SimpleTestCase

from .rules import coordinate, destinations, normalize


class RulesTests(SimpleTestCase):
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
