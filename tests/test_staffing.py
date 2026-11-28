"""Staffing rules. The values below are SYNTHETIC test fixtures, not business rules."""
import unittest

from src.master import MissingDataError
from src.staffing import plan_staff

RULES = {"guests_per_server": 20, "pizzas_per_cook_hour": 30, "drinks_per_bar_staff": 100}


class StaffingTest(unittest.TestCase):
    def test_rounds_up(self):
        self.assertEqual(plan_staff(81, 31, 1, RULES), {"service": 5, "kitchen": 2, "bar": 1})

    def test_zero_demand_needs_nobody(self):
        self.assertEqual(plan_staff(0, 0, 0, RULES), {"service": 0, "kitchen": 0, "bar": 0})

    def test_negative_rejected(self):
        with self.assertRaises(ValueError):
            plan_staff(-1, 0, 0, RULES)

    def test_missing_rule_is_an_error_not_a_guess(self):
        with self.assertRaises(MissingDataError):
            plan_staff(10, 10, 10, {"guests_per_server": 20})


if __name__ == "__main__":
    unittest.main()
