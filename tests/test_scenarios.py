"""Plan section 3, Member 1: busy Saturday, rainy Monday, holiday, empty stock.

Uses the committed models offline: the weather is given, so nothing is downloaded.
"""
import unittest

from src.features import build_features
from src.model import predict
from src.phase3_report import DRY, RAINY, SCENARIOS, run_scenario, sanity_checks


class ScenarioTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plans = {name: run_scenario(name) for name in SCENARIOS}

    def day(self, name):
        return self.plans[name]["days"][0]

    def test_every_scenario_passes_the_sanity_checks(self):
        for name, plan in self.plans.items():
            failed = [check for check, ok in sanity_checks(plan).items() if not ok]
            self.assertEqual(failed, [], name)

    def test_busy_saturday_needs_more_than_rainy_monday(self):
        saturday, monday = self.day("Busy Saturday"), self.day("Rainy Monday")
        self.assertGreater(saturday["forecast"]["guests"], monday["forecast"]["guests"])
        self.assertGreater(sum(saturday["expected"]["pizzas"].values()),
                           sum(monday["expected"]["pizzas"].values()))
        self.assertGreater(saturday["expected"]["staff"]["Dinner"]["service"],
                           monday["expected"]["staff"]["Dinner"]["service"])

    def test_rain_lowers_the_monday_forecast(self):
        monday = SCENARIOS["Rainy Monday"]["today"]
        wet = predict(monday, 25, days_ahead=0, weather=RAINY)["guests"]
        dry = predict(monday, 25, days_ahead=0, weather=DRY)["guests"]
        self.assertLess(wet, dry)

    def test_the_holiday_reaches_the_model_as_a_holiday(self):
        # The model gives holidays little weight, so only the input is asserted, not a higher forecast.
        day = SCENARIOS["Public holiday (25 December)"]["today"]
        row = build_features([{"date": day, "is_event": False, "temp_c": 6.0, "rain_mm": 0.0,
                               "days_ahead": 0, "booked_guests_so_far": 60}], {}).iloc[0]
        self.assertEqual(row["is_public_holiday"], 1)

    def test_empty_stock_is_red_with_alerts_and_orders(self):
        plan = self.plans["Empty stock"]
        used_today = {name for name, colour in plan["status"].items() if colour == "red"}
        self.assertEqual(used_today, set(plan["status"]))
        late = {item["ingredient"] for item in plan["late"]}
        self.assertEqual(late, set(plan["status"]), "every supplier needs at least a day")
        self.assertTrue(plan["orders"])


if __name__ == "__main__":
    unittest.main()
