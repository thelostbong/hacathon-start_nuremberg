"""Stock and ordering. The tables below are SYNTHETIC test fixtures."""
import unittest
from unittest import mock

import pandas as pd

from src import inventory as inventory_module
from src.data_loader import load_master
from src.drinks import drink_list
from src.inventory import load_inventory, load_suppliers, purchase_orders, purchase_plan, stock_status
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


class ExistingStockExpiryTest(unittest.TestCase):
    """Stock age is unknown, so its shelf life counts from today (temporary rule)."""

    def plan(self, days, stock, shelf=3, lead=1, min_order=0):
        inventory = {"basil": {"stock": stock, "unit": "g", "shelf_life_days": shelf}}
        suppliers = {"basil": dict(SUPPLIERS["basil"], lead_time_days=lead, min_order=min_order)}
        return purchase_plan(days, inventory, suppliers, fake_needs)

    def status(self, days, stock, shelf):
        # fake_needs also asks for dough; plenty of it, so only basil's status is under test
        inventory = {"basil": {"stock": stock, "unit": "g", "shelf_life_days": shelf},
                     "dough": {"stock": 10**9, "unit": "g", "shelf_life_days": 999}}
        return stock_status(days, inventory, fake_needs)["basil"]

    def test_expired_stock_leaves_a_gap_that_is_ordered_or_warned(self):
        # 700 g, shelf 3, 100 g a day: days 1-3 are inside the delivery window, day 3 onwards is short
        plan = self.plan([{"A": 50}] * 7, stock=700)
        self.assertEqual(plan["orders"]["S2"][0]["quantity"], 100)  # day 3
        self.assertTrue(any("300 g needed from day 4 is beyond shelf life" in w for w in plan["warnings"]))

    def test_expired_stock_before_delivery_is_too_late(self):
        plan = self.plan([{"A": 50}] * 3, stock=700, shelf=1, lead=2)
        self.assertTrue(any("short by 100 g before a delivery" in w for w in plan["warnings"]))

    def test_unknown_stock_age_is_said_with_spoil_amount(self):
        warnings = self.plan([{"A": 50}] * 7, stock=700)["warnings"]
        self.assertTrue(any("age is unknown" in w and "received today" in w and "may be older" in w
                            for w in warnings), warnings)
        self.assertTrue(any("400 g of current stock" in w and "may spoil" in w for w in warnings), warnings)

    def test_no_age_warning_when_shelf_life_covers_the_horizon(self):
        warnings = self.plan([{"A": 50}] * 3, stock=700)["warnings"]
        self.assertFalse(any("age is unknown" in w or "may spoil" in w for w in warnings), warnings)

    def test_no_age_warning_without_stock(self):
        warnings = self.plan([{"A": 50}] * 7, stock=0)["warnings"]
        self.assertFalse(any("age is unknown" in w for w in warnings), warnings)

    def test_no_spoil_warning_when_stock_is_used_up_in_time(self):
        warnings = self.plan([{"A": 50}] * 7, stock=300)["warnings"]
        self.assertTrue(any("age is unknown" in w for w in warnings), warnings)
        self.assertFalse(any("may spoil" in w for w in warnings), warnings)

    def test_age_warning_even_without_supplier(self):
        inventory = {"basil": {"stock": 700, "unit": "g", "shelf_life_days": 3}}
        warnings = purchase_plan([{"A": 50}] * 7, inventory, {}, fake_needs)["warnings"]
        self.assertTrue(any("basil" in w and "age is unknown" in w for w in warnings), warnings)

    def test_status_applies_expiry(self):
        self.assertEqual(self.status([{"A": 50}] * 7, 700, 3), "yellow")
        self.assertEqual(self.status([{"A": 50}] * 3, 700, 3), "green")
        self.assertEqual(self.status([{}, {}, {}, {"A": 50}], 700, 3), "yellow")

    def test_zero_shelf_life_stock_is_never_usable(self):
        self.assertEqual(self.status([{"A": 50}], 700, 0), "red")
        self.assertEqual(self.status([{}], 700, 0), "green")
        plan = self.plan([{"A": 50}], stock=700, shelf=0, lead=0)
        self.assertEqual(plan["orders"], {})
        self.assertTrue(any("700 g of current stock" in w for w in plan["warnings"]))
        self.assertTrue(any("beyond shelf life" in w for w in plan["warnings"]))

    def test_minimum_surplus_counts_what_existing_stock_already_covers(self):
        # window needs 100 g, stock covers 90 g: only 10 g of the 80 g delivery can be used
        plan = self.plan([{}, {"A": 45}, {"A": 5}, {}], stock=90, min_order=80)
        self.assertEqual(plan["orders"]["S2"][0]["quantity"], 80)
        self.assertTrue(any("70 g surplus may spoil" in w for w in plan["warnings"]), plan["warnings"])

    def test_minimum_surplus_not_warned_when_window_passes_the_horizon(self):
        plan = self.plan([{}, {"A": 45}, {"A": 5}], stock=90, min_order=80)
        self.assertEqual(plan["orders"]["S2"][0]["quantity"], 80)
        self.assertFalse(any("surplus" in w for w in plan["warnings"]), plan["warnings"])


class StockAgeNoteTest(unittest.TestCase):
    """The arrival date of stock is unknown for every ingredient, also long-lasting ones."""

    def test_relying_on_current_stock_is_always_said(self):
        week = purchase_plan([{"B": 1}] * 3, INVENTORY, SUPPLIERS, fake_needs)  # dough lasts 5 days
        self.assertEqual(sum("may be older than counted" in w for w in week["warnings"]), 1)

    def test_no_note_without_any_current_stock_in_use(self):
        plan = purchase_plan([{}, {"A": 1}], {"basil": INVENTORY["basil"], "dough": dict(INVENTORY["dough"], stock=0)},
                             SUPPLIERS, fake_needs)
        self.assertFalse(any("may be older than counted" in w for w in plan["warnings"]))


class BadStockTest(unittest.TestCase):
    """Bad stock data must never look like enough stock."""

    def stock(self, **changes):
        return {"dough": dict(INVENTORY["dough"], **changes)}

    def test_status_refuses_a_unit_that_differs_from_the_recipe(self):
        with self.assertRaisesRegex(ValueError, "dough.*unit"):
            stock_status([{"B": 1}], self.stock(unit="kg"), fake_needs)

    def test_blank_or_negative_stock_is_refused(self):
        for value in (float("nan"), float("inf"), -1.0):
            with self.assertRaisesRegex(ValueError, "dough.*current_stock"):
                stock_status([{"B": 1}], self.stock(stock=value), fake_needs)
            with self.assertRaisesRegex(ValueError, "dough.*current_stock"):
                purchase_plan([{"B": 1}], self.stock(stock=value), SUPPLIERS, fake_needs)


    def test_status_refuses_a_needed_ingredient_without_a_stock_row(self):
        with self.assertRaisesRegex(ValueError, "basil.*not in inventory"):
            stock_status([{"A": 1}], self.stock(), fake_needs)

    def test_bad_shelf_life_is_refused(self):
        for value in (float("nan"), -1):
            with self.assertRaisesRegex(ValueError, "dough.*shelf_life_days"):
                stock_status([{"B": 1}], self.stock(shelf_life_days=value), fake_needs)
            with self.assertRaisesRegex(ValueError, "dough.*shelf_life_days"):
                purchase_plan([{"B": 1}], self.stock(shelf_life_days=value), SUPPLIERS, fake_needs)

    def test_bad_supplier_numbers_are_refused(self):
        for field, value in (("min_order", float("nan")), ("min_order", -5.0), ("lead_time_days", -2),
                             ("lead_time_days", float("nan"))):
            suppliers = {**SUPPLIERS, "dough": dict(SUPPLIERS["dough"], **{field: value})}
            with self.assertRaisesRegex(ValueError, f"dough.*{field}"):
                purchase_plan([{"B": 1}], self.stock(), suppliers, fake_needs)

    def test_an_ingredient_listed_twice_is_refused(self):
        for load, table in ((load_inventory, "inventory"), (load_suppliers, "suppliers")):
            rows = load_master(table)
            doubled = pd.concat([rows, rows.head(1)])
            with mock.patch.object(inventory_module, "load_master", return_value=doubled):
                with self.assertRaisesRegex(ValueError, "more than once"):
                    load()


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
