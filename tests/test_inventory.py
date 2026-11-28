"""Stock and ordering. The tables below are SYNTHETIC test fixtures."""
import unittest

from src.drinks import drink_list
from src.inventory import purchase_orders, purchase_plan, stock_status
from src.prep import prep_list

INVENTORY = {
    "dough": {"stock": 1000, "unit": "g", "shelf_life_days": 5},
    "basil": {"stock": 0, "unit": "g", "shelf_life_days": 2},
}
SUPPLIERS = {
    "dough": {"supplier": "S1", "lead_time_days": 1, "min_order": 500, "email": "x"},
    "basil": {"supplier": "S2", "lead_time_days": 1, "min_order": 0, "email": "y"},
}


def fake_needs(prep):
    """Item A: 250 g dough and 2 g basil. Item B: 250 g dough."""
    out = {}
    if prep.get("A"):
        out["dough"] = (250.0 * prep["A"], "g")
        out["basil"] = (2.0 * prep["A"], "g")
    if prep.get("B"):
        dough = out.get("dough", (0.0, "g"))[0] + 250.0 * prep["B"]
        out["dough"] = (dough, "g")
    return out


class InventoryTest(unittest.TestCase):
    def plan(self, days):
        return purchase_plan(days, INVENTORY, SUPPLIERS, fake_needs)

    def test_enough_stock_orders_nothing(self):
        self.assertEqual(self.plan([{"B": 2}, {"B": 1}])["orders"], {})

    def test_shortfall_is_ordered_and_grouped_by_supplier(self):
        # dough: stock 1000, day 0 uses 1000, day 1 needs 500 -> order 500
        orders = purchase_orders([{"B": 4}, {"B": 2}], inventory=INVENTORY, suppliers=SUPPLIERS, needs=fake_needs)
        self.assertEqual(orders["S1"][0]["quantity"], 500)
        self.assertEqual(orders["S1"][0]["ingredient"], "dough")

    def test_minimum_order_raises_small_quantity(self):
        line = self.plan([{"B": 4}, {"B": 1}])["orders"]["S1"][0]
        self.assertEqual((line["shortfall"], line["quantity"], line["minimum_applied"]), (250, 500, True))

    def test_gap_before_delivery_is_warning_not_order(self):
        plan = self.plan([{"A": 1}])  # basil stock 0, lead time 1 day, needed today
        self.assertNotIn("S2", plan["orders"])
        self.assertTrue(any("basil" in w for w in plan["warnings"]))

    def test_shelf_life_caps_what_is_ordered(self):
        # basil: lead 1, shelf 2 -> days 1 and 2 are covered, day 3 waits for the next order
        plan = self.plan([{}, {"A": 1}, {"A": 1}, {"A": 1}])
        self.assertEqual(plan["orders"]["S2"][0]["quantity"], 4.0)

    def test_demand_beyond_shelf_life_window_warns(self):
        # basil: lead 1, shelf 2 -> day 3 is outside the window; no silent drop
        plan = self.plan([{}, {"A": 1}, {"A": 1}, {"A": 1}])
        self.assertTrue(any("basil" in w and "from day 3" in w for w in plan["warnings"]))

    def test_no_later_warning_when_everything_fits(self):
        plan = self.plan([{}, {"A": 1}, {"A": 1}])
        self.assertFalse(any("order again later" in w for w in plan["warnings"]))

    def test_minimum_above_shelf_life_use_warns(self):
        suppliers = {**SUPPLIERS, "basil": dict(SUPPLIERS["basil"], min_order=100)}
        plan = purchase_plan([{}, {"A": 1}, {"A": 1}], INVENTORY, suppliers, fake_needs)
        self.assertEqual(plan["orders"]["S2"][0]["quantity"], 100)
        self.assertTrue(any("surplus may spoil" in w for w in plan["warnings"]))

    def test_minimum_within_usable_amount_does_not_warn(self):
        suppliers = {**SUPPLIERS, "basil": dict(SUPPLIERS["basil"], min_order=3)}
        plan = purchase_plan([{}, {"A": 1}, {"A": 1}], INVENTORY, suppliers, fake_needs)
        self.assertFalse(any("surplus" in w for w in plan["warnings"]))

    def test_unknown_supplier_warns(self):
        plan = purchase_plan([{"A": 1}], INVENTORY, {}, fake_needs)
        self.assertTrue(any("suppliers.csv" in w for w in plan["warnings"]))

    def test_unit_mismatch_warns_and_does_not_order(self):
        inventory = {"dough": dict(INVENTORY["dough"], unit="kg", stock=0)}
        plan = purchase_plan([{}, {"B": 1}], inventory, SUPPLIERS, fake_needs)
        self.assertEqual(plan["orders"], {})
        self.assertTrue(any("unit" in w for w in plan["warnings"]))

    def test_status_colours(self):
        self.assertEqual(stock_status([{"B": 2}, {"B": 3}], INVENTORY, fake_needs)["dough"], "yellow")
        self.assertEqual(stock_status([{"B": 2}, {"B": 2}], INVENTORY, fake_needs)["dough"], "green")
        self.assertEqual(stock_status([{"A": 1}], INVENTORY, fake_needs)["basil"], "red")


class RealTablesTest(unittest.TestCase):
    """Runs the real (synthetic) master tables through the whole chain."""

    def test_every_ingredient_in_recipes_can_be_planned(self):
        plan = purchase_plan([{**prep_list(150), **drink_list(150)}] * 7)
        self.assertFalse([w for w in plan["warnings"] if "not in" in w or "unit" in w], plan["warnings"])
        for lines in plan["orders"].values():
            for line in lines:
                self.assertGreaterEqual(line["quantity"], line["shortfall"])


if __name__ == "__main__":
    unittest.main()
