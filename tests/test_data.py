"""Phase 1: the committed tables must be consistent and show the patterns in the plan."""
import csv
import importlib.util
import unittest
from collections import defaultdict
from datetime import date, timedelta
from statistics import mean

from src.config import GENERATED_DIR, HISTORY_END, HISTORY_START, MASTER_DIR, MAX_GUESTS_PER_DAY, RANDOM_SEED


def read(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


class HistoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.days = read(GENERATED_DIR / "daily_history.csv")

    def average(self, column, keep):
        return mean(int(d[column]) for d in self.days if keep(d))

    def test_every_day_exactly_once(self):
        expected = [HISTORY_START + timedelta(n) for n in range((HISTORY_END - HISTORY_START).days + 1)]
        self.assertEqual([date.fromisoformat(d["date"]) for d in self.days], expected)

    def test_guest_counts_add_up(self):
        for d in self.days:
            n = {k: int(d[k]) for k in ("reserved_guests", "no_shows", "showed_up", "walk_ins", "total_guests")}
            self.assertTrue(all(v >= 0 for v in n.values()), d["date"])
            self.assertEqual(n["showed_up"], n["reserved_guests"] - n["no_shows"], d["date"])
            self.assertEqual(n["total_guests"], n["showed_up"] + n["walk_ins"], d["date"])
            self.assertLessEqual(n["total_guests"], MAX_GUESTS_PER_DAY, d["date"])

    def test_weekends_summer_rain_and_growth(self):
        weekend = self.average("total_guests", lambda d: d["weekday"] in ("Fri", "Sat"))
        early = self.average("total_guests", lambda d: d["weekday"] in ("Mon", "Tue", "Wed"))
        self.assertGreater(weekend, early * 1.4)
        july = self.average("total_guests", lambda d: d["month"] == "7")
        january = self.average("total_guests", lambda d: d["month"] == "1")
        self.assertGreater(july, january * 1.2)
        wet = self.average("walk_ins", lambda d: float(d["rain_mm"]) >= 5)
        dry = self.average("walk_ins", lambda d: float(d["rain_mm"]) == 0)
        self.assertLess(wet, dry * 0.9)
        last = self.average("total_guests", lambda d: d["date"] >= "2025-11-01")
        first = self.average("total_guests", lambda d: d["date"] < "2024-11-01")
        self.assertGreater(last, first)

    def test_no_show_share_is_realistic(self):
        share = sum(int(d["no_shows"]) for d in self.days) / sum(int(d["reserved_guests"]) for d in self.days)
        self.assertTrue(0.10 <= share <= 0.20, share)

    def test_booking_curve_grows_to_the_final_count(self):
        curve, guests_by_day = defaultdict(dict), defaultdict(dict)
        for row in read(GENERATED_DIR / "booking_curve.csv"):
            curve[row["date"]][int(row["days_ahead"])] = int(row["reservations_so_far"])
            guests_by_day[row["date"]][int(row["days_ahead"])] = int(row["guests_so_far"])
        self.assertEqual(len(curve), len(self.days))
        for d in self.days:
            points = [curve[d["date"]][ahead] for ahead in (7, 3, 1, 0)]
            self.assertEqual(points, sorted(points), d["date"])
            self.assertEqual(points[-1], int(d["reservations_count"]), d["date"])
            guests = [guests_by_day[d["date"]][ahead] for ahead in (7, 3, 1, 0)]
            self.assertEqual(guests, sorted(guests), d["date"])
            self.assertEqual(guests[-1], int(d["reserved_guests"]), d["date"])

    @unittest.skipUnless(importlib.util.find_spec("holidays"), "needs the holidays package")
    def test_generator_reproduces_the_committed_files(self):
        from src.data_generator import generate

        history, curve = generate(HISTORY_START, HISTORY_END, RANDOM_SEED)
        for name, rows in (("daily_history.csv", history), ("booking_curve.csv", curve)):
            as_text = [{k: str(v) for k, v in row.items()} for row in rows]
            self.assertEqual(as_text, read(GENERATED_DIR / name), name)


class MasterDataTest(unittest.TestCase):
    def test_tables_refer_to_each_other(self):
        menu = {r["item"] for r in read(MASTER_DIR / "menu.csv")}
        recipes = read(MASTER_DIR / "recipes.csv")
        stock = {r["ingredient"]: r["unit"] for r in read(MASTER_DIR / "inventory.csv")}
        suppliers = [r["ingredient"] for r in read(MASTER_DIR / "suppliers.csv")]
        self.assertEqual({r["item"] for r in recipes}, menu)
        self.assertEqual({r["ingredient"] for r in recipes}, set(stock))
        self.assertEqual(sorted(suppliers), sorted(stock))
        for row in recipes:
            self.assertEqual(row["unit"], stock[row["ingredient"]], row)

    def test_order_shares_sum_to_one_per_category(self):
        totals = defaultdict(float)
        for row in read(MASTER_DIR / "menu.csv"):
            totals[row["category"]] += float(row["share_of_orders"])
        self.assertEqual(set(totals), {"pizza", "drink"})
        for category, total in totals.items():
            self.assertAlmostEqual(total, 1.0, msg=category)

    def test_supplier_emails_cannot_reach_anyone(self):
        for row in read(MASTER_DIR / "suppliers.csv"):
            self.assertTrue(row["email"].endswith(".example"), row["email"])


if __name__ == "__main__":
    unittest.main()
