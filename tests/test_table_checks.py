"""Hand-edit mistakes in data/master/ must be refused with a clear message, never silently used.

Each test edits a temporary copy of the real tables and loads it the way the app does.
"""
import shutil
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from src import data_loader
from src.config import MASTER_DIR
from src.data_loader import load_master

MOZZARELLA = "Margherita,mozzarella,80,g"
BASIL_STOCK = "basil,200,g,3"
BASIL_SUPPLIER = "basil,Demo Fresh Produce,1,"


@contextmanager
def edited(table: str, old: str | None, new: str):
    """Load from a copy of the tables in which old is replaced by new (old=None appends new)."""
    with tempfile.TemporaryDirectory() as folder:
        shutil.copytree(MASTER_DIR, folder, dirs_exist_ok=True)
        path = Path(folder) / f"{table}.csv"
        text = path.read_text(encoding="utf-8")
        if old is not None:
            assert old in text, old
        path.write_text(text + new if old is None else text.replace(old, new, 1), encoding="utf-8")
        with mock.patch.object(data_loader, "MASTER_DIR", Path(folder)):
            yield


class TableCheckTest(unittest.TestCase):
    def assert_refused(self, table, old, new, message):
        with edited(table, old, new):
            with self.assertRaisesRegex(ValueError, message):
                load_master(table)

    def test_the_committed_tables_load(self):
        for table in data_loader.MASTER_TABLES:
            self.assertGreater(len(load_master(table)), 0, table)

    def test_blank_text_is_refused_not_dropped(self):
        self.assert_refused("recipes", MOZZARELLA, "Margherita,mozzarella,80,", "recipes.*Margherita.*unit is blank")
        self.assert_refused("suppliers", BASIL_SUPPLIER, "basil,,1,", "suppliers.*basil.*supplier is blank")

    def test_bad_numbers_are_refused(self):
        for value in ("", "-1", "inf", "eighty"):
            self.assert_refused("recipes", MOZZARELLA, f"Margherita,mozzarella,{value},g",
                                "recipes.*Margherita / mozzarella.*quantity")
        self.assert_refused("inventory", BASIL_STOCK, "basil,200,g,", "inventory.*basil.*shelf_life_days")

    def test_part_days_are_refused_instead_of_cut_off(self):
        self.assert_refused("suppliers", BASIL_SUPPLIER, "basil,Demo Fresh Produce,1.5,", "basil.*whole")
        self.assert_refused("inventory", BASIL_STOCK, "basil,200,g,2.5", "basil.*whole")

    def test_a_row_listed_twice_is_refused(self):
        self.assert_refused("recipes", None, MOZZARELLA + "\n", "Margherita / mozzarella.*more than once")
        self.assert_refused("inventory", None, BASIL_STOCK + "\n", "basil.*more than once")

    def test_one_ingredient_cannot_have_two_units(self):
        self.assert_refused("recipes", MOZZARELLA, "Margherita,mozzarella,0.08,kg", "mozzarella.*different units")

    def test_menu_shares_must_add_up(self):
        self.assert_refused("menu", "Helles 0.5l,drink,4.50,0.28\n", "", "drink.*add up to 0.72")
        self.assert_refused("menu", "Margherita,pizza", "Margherita,Pizzas", "Margherita.*category")

    def test_missing_column_is_refused(self):
        self.assert_refused("inventory", "shelf_life_days", "shelf_days", "missing column.*shelf_life_days")

    def test_excel_blank_rows_and_stray_spaces_are_harmless(self):
        with edited("inventory", None, ",,,\n , , ,\n"):
            self.assertEqual(len(load_master("inventory")), 25)
        with edited("recipes", MOZZARELLA, " Margherita , mozzarella ,80, g "):
            row = load_master("recipes").query("item == 'Margherita' and ingredient == 'mozzarella'")
            self.assertEqual(list(row["unit"]), ["g"])


if __name__ == "__main__":
    unittest.main()
