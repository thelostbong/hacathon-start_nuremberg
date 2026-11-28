"""Phase 3 start: the prep list, tried with dummy forecast numbers."""
import unittest
from unittest import mock

import pandas as pd

from src import prep
from src.data_loader import load_master


class PrepListTest(unittest.TestCase):
    def test_pizza_counts_add_up_to_guests_times_the_historical_rate(self):
        result = prep.prep_list(100, pizzas_per_guest=0.72)
        self.assertEqual(sum(result.values()), 72)
        menu = load_master("menu")
        self.assertEqual(set(result), set(menu.loc[menu["category"] == "pizza", "item"]))
        self.assertTrue(all(isinstance(count, int) and count >= 0 for count in result.values()))
        self.assertEqual(max(result, key=result.get), "Margherita")

    def test_total_is_rounded_up_so_prep_does_not_fall_short(self):
        self.assertEqual(sum(prep.prep_list(95, pizzas_per_guest=0.72).values()), 69)  # 68.4

    def test_no_guests_means_no_pizzas(self):
        self.assertEqual(sum(prep.prep_list(0, pizzas_per_guest=0.72).values()), 0)

    def test_negative_guests_are_rejected(self):
        with self.assertRaises(ValueError):
            prep.prep_list(-1)

    def test_default_rate_comes_from_the_history(self):
        self.assertAlmostEqual(prep.historical_pizzas_per_guest(), 0.72, places=2)
        self.assertEqual(prep.prep_list(95), prep.prep_list(95, prep.historical_pizzas_per_guest()))


class IngredientNeedsTest(unittest.TestCase):
    def test_quantities_follow_the_recipes(self):
        needs = prep.ingredient_needs({"Margherita": 10, "Marinara": 2})
        self.assertEqual(needs["flour 00"], (12 * 155, "g"))
        self.assertEqual(needs["mozzarella"], (10 * 80, "g"))
        self.assertEqual(needs["garlic"], (2 * 5, "g"))
        self.assertNotIn("salami", needs)

    def test_blank_or_negative_recipe_quantity_is_rejected_not_dropped(self):
        for value in (float("nan"), -1.0):
            recipes = load_master("recipes")
            recipes.loc[(recipes["item"] == "Margherita") & (recipes["ingredient"] == "mozzarella"), "quantity"] = value
            with mock.patch.object(prep, "load_master", return_value=recipes):
                with self.assertRaisesRegex(ValueError, "Margherita.*mozzarella"):
                    prep.ingredient_needs({"Margherita": 10})

    def test_unknown_item_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Hawaii"):
            prep.ingredient_needs({"Hawaii": 1})


if __name__ == "__main__":
    unittest.main()
