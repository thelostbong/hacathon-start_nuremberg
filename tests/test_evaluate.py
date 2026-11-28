"""Phase 2: time split, metrics and report. Fake modules stand in for the features and model."""
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from src import evaluate


def daily_frame(start: str = "2024-01-01", end: str = "2025-12-31") -> pd.DataFrame:
    """Four rows per day, one per days_ahead. Every day has 100 guests."""
    rows = [
        {"date": day, "weekday": day.weekday(), "days_ahead": ahead, "booked_guests_so_far": 80,
         "reserved_guests": 80, "showed_up": 70, "walk_ins": 30, "total_guests": 100}
        for day in pd.date_range(start, end)
        for ahead in (7, 3, 1, 0)
    ]
    return pd.DataFrame(rows)


class TimeSplitTest(unittest.TestCase):
    def setUp(self):
        # shuffled, so the split cannot depend on row order
        self.frame = daily_frame().sample(frac=1, random_state=1)
        self.train, self.valid, self.test = evaluate.time_split(self.frame)

    def test_a_date_is_in_exactly_one_part(self):
        train, valid, test = (set(part["date"]) for part in (self.train, self.valid, self.test))
        self.assertFalse(train & valid)
        self.assertFalse(train & test)
        self.assertFalse(valid & test)
        self.assertEqual(train | valid | test, set(self.frame["date"]))
        self.assertEqual(len(self.train) + len(self.valid) + len(self.test), len(self.frame))

    def test_test_dates_are_strictly_the_latest(self):
        self.assertLess(self.train["date"].max(), self.valid["date"].min())
        self.assertLess(self.valid["date"].max(), self.test["date"].min())
        self.assertEqual(self.test["date"].max(), self.frame["date"].max())

    def test_parts_cover_the_requested_months(self):
        self.assertEqual(self.test["date"].min(), pd.Timestamp("2025-07-01"))
        self.assertEqual(self.valid["date"].min(), pd.Timestamp("2025-03-31"))
        self.assertEqual(self.valid["date"].max(), pd.Timestamp("2025-06-30"))

    def test_too_little_history_raises(self):
        with self.assertRaises(ValueError):
            evaluate.time_split(daily_frame("2025-06-01", "2025-12-31"))


class MetricsTest(unittest.TestCase):
    def test_mae(self):
        self.assertAlmostEqual(evaluate.mae([10, 20, 30], [12, 20, 25]), 7 / 3)

    def test_coverage_counts_the_range_ends_as_inside(self):
        self.assertAlmostEqual(evaluate.coverage([10, 20, 30, 40], [10, 15, 31, 30], [12, 20, 35, 39]), 0.5)


class ReportTest(unittest.TestCase):
    def report(self) -> str:
        test = pd.DataFrame({
            "date": pd.to_datetime(["2025-07-01", "2025-07-01", "2025-07-02", "2025-07-02"]),
            "days_ahead": [0, 7, 0, 7],
            "total_guests": [100, 100, 100, 100],
        })
        forecast = pd.DataFrame({"guests": [90, 120, 90, 120], "low": [80, 110, 80, 90],
                                 "high": [110, 130, 110, 130]})
        baseline = [98.0, 105.0, 102.0, 95.0]
        gain = pd.Series({"temp_c": 25.0, "weekday": 75.0})
        return evaluate.build_report(test, baseline, forecast, gain, 0.8)

    def test_mae_overall_and_per_days_ahead(self):
        text = self.report()
        self.assertIn("| overall | 4 | 3.50 | 15.00 | +11.50 |", text)
        self.assertIn("| 0 | 2 | 2.00 | 10.00 | +8.00 |", text)
        self.assertIn("| 7 | 2 | 5.00 | 20.00 | +15.00 |", text)

    def test_coverage_per_days_ahead(self):
        text = self.report()
        self.assertIn("| 0 | 2 | 100.0% |", text)
        self.assertIn("| 7 | 2 | 50.0% |", text)

    def test_importance_is_sorted_by_gain(self):
        text = self.report()
        self.assertIn("| weekday | 75 | 75.0% |", text)
        self.assertLess(text.index("| weekday |"), text.index("| temp_c |"))

    def test_states_the_limits(self):
        text = self.report().lower()
        for phrase in ("synthetic", "observed weather, not a forecast", "early stopping"):
            self.assertIn(phrase, text)


class FakeBooster:
    best_iteration = 17

    def feature_name(self) -> list[str]:
        return ["weekday"]

    def feature_importance(self, importance_type: str) -> list[float]:
        assert importance_type == "gain"
        return [1.0]


class RunTest(unittest.TestCase):
    def test_test_dates_never_reach_training_and_final_models_are_saved(self):
        frame = daily_frame()
        trained, saved = [], []

        def train_models(train, valid):
            trained.append((train, valid))
            return {"guests": FakeBooster()}

        def train_final(rows, rounds):
            trained.append((rows, rounds))
            return "final models"

        def predict_frame(models, rows):
            return pd.DataFrame({"guests": 100, "low": 90, "high": 110}, index=rows.index)

        features = types.SimpleNamespace(training_frame=lambda history, curve: frame)
        model = types.SimpleNamespace(QUANTILES={"low": 0.1, "high": 0.9}, train_models=train_models,
                                      predict_frame=predict_frame, train_final=train_final,
                                      save_models=saved.append)
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.dict(sys.modules, {"src.features": features, "src.model": model}):
            path = Path(folder) / "evaluation.md"
            evaluate.run(path)
            text = path.read_text(encoding="utf-8")

        _, _, test = evaluate.time_split(frame)
        train, valid = trained[0]
        self.assertLess(max(train["date"].max(), valid["date"].max()), test["date"].min())
        final_rows, rounds = trained[1]
        self.assertEqual(len(final_rows), len(frame))
        self.assertEqual(rounds, {"guests": FakeBooster.best_iteration})
        self.assertEqual(saved, ["final models"])
        # every day is 100 guests: the fake model is exact, the baseline is 80 * 70/80 + 30 = 100
        self.assertIn(f"| overall | {len(test)} | 0.00 | 0.00 | +0.00 |", text)


if __name__ == "__main__":
    unittest.main()
