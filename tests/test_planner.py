"""The weekly plan connects the forecast to prep, staffing, orders and drafts. Offline."""
import unittest
from datetime import date, timedelta

from src.planner import plan_week, prep_summary, staff_lines, stock_table, typical_bookings, week_dates

TODAY = date(2026, 12, 1)


def fake_forecast(day, booked, event, days_ahead, weather):
    return {"guests": 100, "low": 90, "high": 130}


def plan(pending=(), forecast=fake_forecast, **changes):
    arguments = {"weather": lambda day: {"temp_c": 5.0, "rain_mm": 0.0, "source": "test"},
                 "warn": lambda day, booked, offset: [f"warning {offset}"], **changes}
    return plan_week(TODAY, {d: 40 for d in week_dates(TODAY)}, {TODAY}, list(pending),
                     forecast=forecast, **arguments)


class PlanWeekTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = plan()

    def test_seven_days_with_the_right_forecast_inputs(self):
        seen = []

        def recording(day, booked, event, days_ahead, weather):
            seen.append((day, booked, event, days_ahead))
            return fake_forecast(day, booked, event, days_ahead, weather)

        result = plan(forecast=recording)
        self.assertEqual(seen, [(TODAY + timedelta(n), 40, n == 0, n) for n in range(7)])
        self.assertEqual([d["warnings"] for d in result["days"]], [[f"warning {n}"] for n in range(7)])

    def test_prep_and_staff_use_the_expected_and_busy_forecast(self):
        day = self.plan["days"][0]
        self.assertEqual(sum(day["expected"]["pizzas"].values()), 72)  # 100 guests x 0.72, rounded up
        self.assertEqual(sum(day["busy"]["pizzas"].values()), 94)  # 130 guests
        self.assertEqual(prep_summary(day).split(",")[0], "Make 72 dough balls")
        self.assertIn("kg mozzarella", prep_summary(day))
        self.assertRegex(staff_lines(day)[1], r"^Tuesday dinner: \d+ service, \d+ kitchen, \d+ bar$")

    def test_orders_use_the_upper_forecast_as_safety_stock(self):
        lower = plan(forecast=lambda *a, **k: {"guests": 100, "low": 90, "high": 100})

        def flour(result):
            return sum(line["quantity"] for lines in result["orders"].values() for line in lines
                       if line["ingredient"] == "flour 00")

        self.assertGreater(flour(self.plan), flour(lower))

    def test_each_ordering_supplier_gets_an_unsent_draft(self):
        self.assertEqual(set(self.plan["emails"]), set(self.plan["orders"]))
        for draft in self.plan["emails"].values():
            self.assertIn("DRAFT", draft.splitlines()[0])
            self.assertIn(".example", draft)

    def test_a_recorded_order_is_not_ordered_again(self):
        supplier, lines = next(iter(self.plan["orders"].items()))
        placed = [{"ingredient": line["ingredient"], "quantity": line["quantity"],
                   "arrival_date": TODAY + timedelta(line["lead_time_days"])} for line in lines]
        again = plan(pending=placed)
        self.assertNotIn(supplier, again["orders"])
        self.assertNotIn(supplier, again["emails"])

    def test_shortage_before_delivery_shows_whatever_the_colour(self):
        rows = stock_table(self.plan)
        late = {item["ingredient"] for item in self.plan["late"]}
        self.assertTrue(late, "the demo stock runs short before some deliveries")
        for row in rows:
            self.assertEqual(bool(row["Shortage before delivery"]), row["Ingredient"] in late, row)
        self.assertEqual({row["Ingredient"] for row in rows[:len(late)]}, late, "alerts come first")

    def test_warnings_name_dates_not_day_numbers(self):
        text = " ".join(self.plan["warnings"])
        self.assertNotRegex(text, r"from day \d")
        self.assertIn("needed from Sat 05 Dec", text)  # basil: day 4 after Tue 01 Dec

    def test_delivery_warnings_name_dates_too(self):
        arriving = [{"ingredient": "basil", "quantity": 5000.0, "arrival_date": TODAY}]
        text = " ".join(plan(pending=arriving)["warnings"])
        self.assertNotRegex(text, r"\b(on|from) day \d")
        self.assertIn("arriving on Tue 01 Dec", text)

    def test_missing_booking_day_is_refused(self):
        bookings = {d: 40 for d in week_dates(TODAY)[:-1]}
        with self.assertRaisesRegex(ValueError, "2026-12-07"):
            plan_week(TODAY, bookings, set(), [])

    def test_typical_bookings_cover_the_week(self):
        typical = typical_bookings(TODAY)
        self.assertEqual(list(typical), week_dates(TODAY))
        self.assertGreater(typical[TODAY], typical[TODAY + timedelta(6)])


if __name__ == "__main__":
    unittest.main()
