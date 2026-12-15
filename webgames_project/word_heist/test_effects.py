from django.test import SimpleTestCase

from .effects import movement_allowance, direction_axis


class EffectRulesTests(SimpleTestCase):
    def test_adjustments_preserve_original_roll_and_configured_axis(self):
        self.assertEqual(movement_allowance(1, {"code": "SECURITY_LOCKDOWN", "value": 2}), 1)
        self.assertEqual(movement_allowance(5, {"code": "SECURITY_LOCKDOWN", "value": 2}), 2)
        self.assertEqual(movement_allowance(4, {"code": "SECURITY_BLACKOUT", "value": 2}), 6)
        self.assertEqual(movement_allowance(4, {}), 4)
        self.assertEqual(direction_axis("vertical", {"code": "CRACKED_CIPHER"}), "horizontal")
