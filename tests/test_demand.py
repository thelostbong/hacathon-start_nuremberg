"""Drink and ingredient demand."""
import unittest

from src.drinks import drink_list
from src.prep import ingredient_needs, prep_list


class DemandTest(unittest.TestCase):
    def test_drinks_add_up_to_the_rounded_total(self):
        counts = drink_list(100, drinks_per_guest=1.5)
        self.assertEqual(sum(counts.values()), 150)
        self.assertEqual(len(counts), 6)

    def test_drinks_reject_negative(self):
        with self.assertRaises(ValueError):
            drink_list(-1)

    def test_pizza_and_drink_prep_feed_ingredient_needs(self):
        needs = ingredient_needs({**prep_list(100), **drink_list(100)})
        self.assertIn("mozzarella", needs)
        self.assertIn("helles beer", needs)
        self.assertEqual(needs["mozzarella"][1], "g")


if __name__ == "__main__":
    unittest.main()
