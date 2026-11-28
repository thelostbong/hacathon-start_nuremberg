"""Recorded orders. Every file here is a temporary one; data/local is never touched."""
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

from src import pending
from src.pending import add_order, load_pending, save_pending, to_deliveries

TODAY = date(2026, 11, 28)
HEADER = "ingredient,quantity,arrival_date\n"
ROW = {"ingredient": "basil", "quantity": 100.0, "arrival_date": date(2026, 12, 1)}


class TempFileTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "local" / "pending_orders.csv"

    def write(self, text, encoding="utf-8"):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(text, encoding=encoding)


class LoadTest(TempFileTest):
    def test_missing_file_is_empty(self):
        self.assertEqual(load_pending(self.path), [])

    def test_excel_bom_blank_rows_spaces_and_trailing_commas(self):
        self.write("ingredient,quantity,arrival_date,\n,,,\n basil , 100 ,2026-12-01,\n\n , , \n",
                   encoding="utf-8-sig")
        self.assertEqual(load_pending(self.path), [ROW])

    def test_bad_rows_are_refused_and_named(self):
        for row, problem in (("unicorn,5,2026-12-01", "unicorn.*inventory"),
                             (",5,2026-12-01", "inventory"),
                             ("basil,0,2026-12-01", "quantity"), ("basil,-1,2026-12-01", "quantity"),
                             ("basil,nan,2026-12-01", "quantity"), ("basil,inf,2026-12-01", "quantity"),
                             ('basil,"1,000",2026-12-01', "quantity"), ("basil,,2026-12-01", "quantity"),
                             ("basil,5,", "arrival_date"), ("basil,5,01.12.2026", "arrival_date"),
                             ("basil,5,2026-02-30", "arrival_date"), ("basil,5", "arrival_date"),
                             ("basil,5,2026-12-01,extra", "more cells")):
            with self.subTest(row=row):
                self.write(HEADER + "basil,1,2026-12-01\n" + row + "\n")
                with self.assertRaisesRegex(ValueError, f"row 3.*{problem}"):
                    load_pending(self.path)

    def test_wrong_header_is_refused(self):
        for text in ("", "basil,100,2026-12-01\n", "ingredient;quantity;arrival_date\n"):
            with self.subTest(text=text):
                self.write(text)
                with self.assertRaisesRegex(ValueError, "pending_orders.csv.*first row"):
                    load_pending(self.path)

    def test_file_that_is_not_utf8_is_refused_by_name(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes(HEADER.encode() + b"basil\xe4,1,2026-12-01\n")
        with self.assertRaisesRegex(ValueError, "pending_orders.csv.*UTF-8"):
            load_pending(self.path)

    def test_default_path_is_read_at_call_time(self):
        with mock.patch.object(pending, "PENDING_PATH", self.path):
            save_pending([ROW])
            self.assertEqual(load_pending(), [ROW])
        self.assertTrue(self.path.exists())


class SaveTest(TempFileTest):
    def test_round_trip_and_replace(self):
        save_pending([ROW, ROW], self.path)
        save_pending([ROW], self.path)
        self.assertEqual(load_pending(self.path), [ROW])
        save_pending([], self.path)
        self.assertEqual(load_pending(self.path), [])

    def test_bad_row_leaves_the_old_file(self):
        save_pending([ROW], self.path)
        for changes in ({"quantity": 0}, {"quantity": float("nan")}, {"quantity": None},
                        {"ingredient": "unicorn"}, {"arrival_date": None},
                        {"arrival_date": datetime(2026, 12, 1, 8)}):
            with self.subTest(changes=changes):
                with self.assertRaisesRegex(ValueError, "row 3"):
                    save_pending([ROW, {**ROW, **changes}], self.path)
                self.assertEqual(load_pending(self.path), [ROW])

    def test_failed_replace_keeps_the_old_file_and_no_leftover(self):
        save_pending([ROW], self.path)
        with mock.patch("os.replace", side_effect=PermissionError("open in Excel")):
            with self.assertRaises(PermissionError):
                save_pending([ROW, ROW], self.path)
        self.assertEqual(load_pending(self.path), [ROW])
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])


class AddOrderTest(TempFileTest):
    LINE = {"ingredient": "basil", "quantity": 100, "lead_time_days": 3}

    def test_appends_with_arrival_from_lead_time(self):
        add_order([self.LINE], TODAY, self.path)
        add_order([{**self.LINE, "lead_time_days": 0}], TODAY, self.path)
        self.assertEqual(load_pending(self.path), [ROW, {**ROW, "arrival_date": TODAY}])

    def test_bad_existing_file_is_not_overwritten(self):
        self.write(HEADER + "basil,oops,2026-12-01\n")
        with self.assertRaises(ValueError):
            add_order([self.LINE], TODAY, self.path)
        self.assertIn("oops", self.path.read_text(encoding="utf-8"))


class ToDeliveriesTest(unittest.TestCase):
    def test_day_indexes_count_from_today(self):
        rows = [ROW, {**ROW, "quantity": 5.0, "arrival_date": TODAY}]
        self.assertEqual(to_deliveries(rows, TODAY), ({"basil": [(100.0, 3), (5.0, 0)]}, []))

    def test_overdue_row_is_not_counted_and_warned(self):
        deliveries, warnings = to_deliveries([{**ROW, "arrival_date": date(2026, 11, 27)}], TODAY)
        self.assertEqual(deliveries, {})
        self.assertEqual(len(warnings), 1)
        for part in ("basil", "2026-11-27", "not counted", "inventory.csv", "change the date"):
            self.assertIn(part, warnings[0])


if __name__ == "__main__":
    unittest.main()
