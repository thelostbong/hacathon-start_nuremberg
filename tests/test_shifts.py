"""Shift planning. Ratios written to temp files here are SYNTHETIC test fixtures, not business rules."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import shifts
from src.master import MissingDataError

HEADER = "rule,value,unit,confirmed_by\n"
CONFIRMED = (
    "guests_per_server,25,guests,SYNTHETIC TEST\n"
    "pizzas_per_cook_hour,40,pizzas,SYNTHETIC TEST\n"
    "drinks_per_bar_staff,100,drinks,SYNTHETIC TEST\n"
)
DEMO_HEADER = "rule,value,unit\n"
DEMO = {"guests_per_server": "20", "pizzas_per_cook_hour": "30", "drinks_per_bar_staff": "60",
        "lunch_share": "0.35", "peak_hour_share": "0.40"}
RATIOS = {"guests_per_server": 20.0, "pizzas_per_cook_hour": 30.0, "drinks_per_bar_staff": 60.0}


def demo_text(**changes: str | None) -> str:
    """The demo table as CSV text. A change of None drops that row."""
    values = {**DEMO, **changes}
    return DEMO_HEADER + "".join(f"{name},{value},test\n" for name, value in values.items() if value is not None)


class TempFiles(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def write(self, name: str, text: str) -> Path:
        path = self.folder / name
        path.write_text(text, encoding="utf-8")
        return path

    def load(self, rules: str = HEADER, demo: str | None = None) -> shifts.Assumptions:
        return shifts.load_assumptions(self.write("rules.csv", rules),
                                       self.write("demo.csv", demo_text() if demo is None else demo))


class LoadAssumptionsTest(TempFiles):
    def test_header_only_rules_use_demo_ratios(self):
        for rules in (HEADER, HEADER + ",,,\n\n"):
            with self.subTest(rules=rules):
                self.assertEqual(self.load(rules), shifts.Assumptions(RATIOS, 0.35, 0.40, False))

    def test_shipped_demo_file_holds_the_approved_values(self):
        found = shifts.load_assumptions(self.write("rules.csv", HEADER))
        self.assertEqual(found, shifts.Assumptions(RATIOS, 0.35, 0.40, False))

    def test_default_paths_are_read_at_call_time(self):
        rules = self.write("rules.csv", HEADER + CONFIRMED)
        demo = self.write("demo.csv", demo_text(lunch_share="0.5"))
        with mock.patch.object(shifts, "MASTER_DIR", rules.parent), mock.patch.object(shifts, "DEMO_PATH", demo):
            found = shifts.load_assumptions()
        self.assertEqual((found.lunch_share, found.ratios_confirmed), (0.5, True))

    def test_confirmed_rules_replace_demo_ratios(self):
        found = self.load(HEADER + CONFIRMED + "other_rule,5,x,SYNTHETIC TEST\n")
        self.assertEqual(found.rules, {"guests_per_server": 25.0, "pizzas_per_cook_hour": 40.0,
                                       "drinks_per_bar_staff": 100.0})
        self.assertTrue(found.ratios_confirmed)
        self.assertEqual((found.lunch_share, found.peak_hour_share), (0.35, 0.40))

    def test_partly_filled_or_invalid_rules_never_fall_back_to_demo(self):
        cases = {
            "one rule only": HEADER + "guests_per_server,25,guests,SYNTHETIC TEST\n",
            "unrelated rule only": HEADER + "other_rule,5,x,SYNTHETIC TEST\n",
            "unconfirmed": HEADER + CONFIRMED.replace("SYNTHETIC TEST", "", 1),
            "bad value": HEADER + CONFIRMED.replace(",25,", ",many,"),
            "values not filled in": HEADER + "guests_per_server,,,\n",
            "empty file": "",
            "blank lines only": "\n\n",
            "wrong separator, no rows": HEADER.replace(",", ";"),
        }
        for label, text in cases.items():
            with self.subTest(label):
                with self.assertRaises(MissingDataError):
                    self.load(text)

    def test_missing_rules_file_is_an_error(self):
        with self.assertRaises(FileNotFoundError):
            shifts.load_assumptions(self.folder / "absent.csv", self.write("demo.csv", demo_text()))

    def test_bad_demo_values_are_refused(self):
        bad = {name: ("0", "-1", "nan", "inf", "", "many") for name in DEMO}
        for name in ("lunch_share", "peak_hour_share"):
            bad[name] += ("1", "1.5", "35")
        for name, values in bad.items():
            for value in values:
                with self.subTest(name=name, value=value):
                    with self.assertRaisesRegex(MissingDataError, name):
                        self.load(demo=demo_text(**{name: value}))

    def test_bad_demo_values_are_refused_even_with_confirmed_ratios(self):
        with self.assertRaisesRegex(MissingDataError, "lunch_share"):
            self.load(HEADER + CONFIRMED, demo_text(lunch_share="2"))

    def test_bad_demo_file_shape_is_refused(self):
        cases = {
            "missing rule": (demo_text(peak_hour_share=None), "peak_hour_share"),
            "header only": (DEMO_HEADER, "lunch_share"),
            "repeated rule": (demo_text() + "lunch_share,0.5,test\n", "lunch_share"),
            "unknown rule": (demo_text() + "lunch_shar,0.5,test\n", "lunch_shar"),
            "decimal comma": (demo_text(lunch_share="0,35"), "lunch_share"),
            "wrong separator": (demo_text().replace(",", ";"), "missing column"),
        }
        for label, (text, pattern) in cases.items():
            with self.subTest(label):
                with self.assertRaisesRegex(MissingDataError, pattern):
                    self.load(demo=text)


class PlanDayStaffTest(unittest.TestCase):
    assumptions = shifts.Assumptions(RATIOS, 0.35, 0.40, False)

    def test_splits_the_day_and_uses_the_peak_hour(self):
        # lunch: 70 guests, peak 28 pizzas and 56 drinks. dinner: 130 guests, peak 52 and 104.
        self.assertEqual(shifts.plan_day_staff(200, 200, 400, self.assumptions), {
            "Lunch": {"service": 4, "kitchen": 1, "bar": 1},
            "Dinner": {"service": 7, "kitchen": 2, "bar": 2},
        })

    def test_demand_is_rounded_up_before_staffing(self):
        # 61 drinks x 0.65 dinner x 0.40 peak = 15.86, so 16 drinks need 2 people at 15.9 each.
        assumptions = shifts.Assumptions({**RATIOS, "drinks_per_bar_staff": 15.9}, 0.35, 0.40, False)
        self.assertEqual(shifts.plan_day_staff(0, 0, 61, assumptions)["Dinner"]["bar"], 2)

    def test_float_noise_does_not_add_a_person(self):
        self.assertGreater(100 * 0.07, 7)  # the noise this test is about
        ratios = {"guests_per_server": 7, "pizzas_per_cook_hour": 7, "drinks_per_bar_staff": 7}
        lunch = shifts.plan_day_staff(100, 100, 100, shifts.Assumptions(ratios, 0.07, 1 - 1e-12, False))["Lunch"]
        self.assertEqual(lunch, {"service": 1, "kitchen": 1, "bar": 1})

    def test_zero_demand_needs_nobody(self):
        nobody = {"service": 0, "kitchen": 0, "bar": 0}
        self.assertEqual(shifts.plan_day_staff(0, 0, 0, self.assumptions), {"Lunch": nobody, "Dinner": nobody})

    def test_negative_demand_is_rejected_even_if_it_would_round_to_zero(self):
        for demand in ((-1, 0, 0), (0, -1, 0), (0, 0, -1)):
            with self.subTest(demand=demand):
                with self.assertRaises(ValueError):
                    shifts.plan_day_staff(*demand, self.assumptions)


if __name__ == "__main__":
    unittest.main()
