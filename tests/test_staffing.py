"""Staffing rules. The values below are SYNTHETIC test fixtures, not business rules."""
import tempfile
import unittest
from pathlib import Path

from src.master import MissingDataError, load_rules
from src.staffing import plan_staff

RULES = {"guests_per_server": 20, "pizzas_per_cook_hour": 30, "drinks_per_bar_staff": 100}

HEADER = "rule,value,unit,confirmed_by\n"
CONFIRMED = (
    "guests_per_server,20,guests,SYNTHETIC TEST\n"
    "pizzas_per_cook_hour,30,pizzas,SYNTHETIC TEST\n"
    "drinks_per_bar_staff,100,drinks,SYNTHETIC TEST\n"
)


class StaffingTest(unittest.TestCase):
    def test_rounds_up(self):
        self.assertEqual(plan_staff(81, 31, 1, RULES), {"service": 5, "kitchen": 2, "bar": 1})

    def test_zero_demand_needs_nobody(self):
        self.assertEqual(plan_staff(0, 0, 0, RULES), {"service": 0, "kitchen": 0, "bar": 0})

    def test_negative_rejected(self):
        with self.assertRaises(ValueError):
            plan_staff(-1, 0, 0, RULES)

    def test_missing_rule_is_an_error_not_a_guess(self):
        with self.assertRaises(MissingDataError):
            plan_staff(10, 10, 10, {"guests_per_server": 20})

    def test_bad_value_in_dict_is_rejected(self):
        for bad in (0, -20, float("nan"), float("inf"), "20", "", None, True):
            for name in RULES:
                with self.subTest(name=name, bad=bad):
                    with self.assertRaisesRegex(MissingDataError, f"{name}.*greater than 0"):
                        plan_staff(10, 10, 10, {**RULES, name: bad})


class LoadRulesTest(unittest.TestCase):
    def load(self, text: str, encoding: str = "utf-8") -> dict[str, float]:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "rules.csv"
            path.write_text(text, encoding=encoding)
            return load_rules(path)

    def assert_refused(self, text: str, pattern: str, encoding: str = "utf-8") -> None:
        with self.assertRaisesRegex(MissingDataError, pattern):
            self.load(text, encoding)

    def test_confirmed_file_loads_and_plans(self):
        rules = self.load(HEADER + CONFIRMED)
        self.assertEqual(rules, RULES)
        self.assertEqual(plan_staff(81, 31, 1, rules), {"service": 5, "kitchen": 2, "bar": 1})

    def test_header_only_or_empty_file_is_refused(self):
        for text in (HEADER, HEADER + ",,,\n", ""):
            with self.subTest(text=text):
                self.assert_refused(text, "no rules yet")

    def test_blank_confirmed_by_is_refused(self):
        for who in ("", "   "):
            with self.subTest(who=who):
                self.assert_refused(HEADER + f"guests_per_server,20,guests,{who}\n",
                                    "guests_per_server.*no confirmed_by")

    def test_short_row_is_refused(self):
        self.assert_refused(HEADER + "guests_per_server,20\n", "guests_per_server.*no confirmed_by")

    def test_bad_value_is_refused(self):
        for bad in ("0", "-20", "nan", "inf", "-inf", "1e999", "twenty", "", "   ", '"2,5"'):
            with self.subTest(bad=bad):
                self.assert_refused(HEADER + f"guests_per_server,{bad},guests,SYNTHETIC TEST\n",
                                    "guests_per_server.*greater than 0")

    def test_rule_listed_twice_is_refused(self):
        for second in ("guests_per_server,20", " guests_per_server ,25"):
            with self.subTest(second=second):
                self.assert_refused(HEADER + CONFIRMED + f"{second},guests,SYNTHETIC TEST\n",
                                    "guests_per_server.*more than once")

    def test_row_without_rule_name_is_refused(self):
        self.assert_refused(HEADER + ",20,guests,SYNTHETIC TEST\n", "row 2.*no rule name")

    def test_unquoted_comma_does_not_shift_columns_silently(self):
        self.assert_refused(HEADER + "guests_per_server,2,5,guests,SYNTHETIC TEST\n",
                            "guests_per_server.*more cells")

    def test_decimal_comma_with_blank_confirmer_is_not_read_as_confirmed(self):
        self.assert_refused(HEADER + "guests_per_server,2,5,guests,\n", "guests_per_server.*more cells")

    def test_excel_utf8_export_with_bom_blank_rows_and_spaces_loads(self):
        text = HEADER + CONFIRMED.replace("guests_per_server,20", " guests_per_server , 20 ") + ",,,\n\n"
        self.assertEqual(self.load(text, "utf-8-sig"), RULES)

    def test_semicolon_separated_file_is_refused(self):
        self.assert_refused((HEADER + CONFIRMED).replace(",", ";"), "missing column.*comma")

    def test_non_utf8_file_is_refused(self):
        text = HEADER + "guests_per_server,20,guests,SYNTHETIC TÜST\n"
        self.assert_refused(text, "CSV UTF-8", "cp1252")


class RoundingTest(unittest.TestCase):
    def test_float_noise_does_not_add_a_person(self):
        rules = {"guests_per_server": 5.6, "pizzas_per_cook_hour": 0.7, "drinks_per_bar_staff": 1}
        self.assertEqual(plan_staff(84, 21, 0, rules), {"service": 15, "kitchen": 30, "bar": 0})


if __name__ == "__main__":
    unittest.main()
