"""Phase 2: the guest forecast model. No network; models are saved to temp directories only."""
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from src import config, model

# Copied from docs/phase2_interfaces.md.
COLUMNS = [
    "weekday", "month", "day_of_year", "is_public_holiday", "is_day_before_holiday",
    "is_school_holiday", "is_event", "temp_c", "rain_mm", "days_ahead", "booked_guests_so_far",
    "same_weekday_mean", "recent_mean",
]
WEATHER = {"temp_c": 10.0, "rain_mm": 0.0, "source": "typical"}


def synthetic_frame(rows: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    frame = pd.DataFrame({column: rng.integers(0, 10, rows).astype(float) for column in COLUMNS})
    frame["booked_guests_so_far"] = rng.integers(20, 150, rows)
    frame["total_guests"] = frame["booked_guests_so_far"] + 20 + rng.integers(-10, 11, rows)
    return frame


def fake_features(days: list[dict], history: dict) -> pd.DataFrame:
    return pd.DataFrame([{column: day.get(column, 1.0) for column in COLUMNS} for day in days])


class Constant:
    """Stands in for a booster so that raw predictions can be chosen."""

    def __init__(self, values: list[float]):
        self.values = values

    def predict(self, features: pd.DataFrame) -> np.ndarray:
        return np.array(self.values)


class TrainedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.train = synthetic_frame(600, 1)
        cls.valid = synthetic_frame(150, 2)
        cls.models = model.train_models(cls.train, cls.valid)

    def test_feature_columns_match_contract(self):
        self.assertEqual(list(model.FEATURE_COLUMNS), COLUMNS)

    def test_learns_the_signal(self):
        result = model.predict_frame(self.models, self.valid)
        self.assertEqual(set(self.models), {"guests", "low", "high"})
        self.assertLess((result["guests"] - self.valid["total_guests"]).abs().mean(), 12)

    def test_training_is_deterministic(self):
        again = model.train_models(self.train, self.valid)
        for name, booster in self.models.items():
            self.assertEqual(booster.model_to_string(), again[name].model_to_string(), name)

    def test_save_load_round_trip_and_size(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp) / "new"
            model.save_models(self.models, directory)
            for path in directory.iterdir():
                self.assertLess(path.stat().st_size, 700_000, path.name)
            pd.testing.assert_frame_equal(
                model.predict_frame(model.load_models(directory), self.valid),
                model.predict_frame(self.models, self.valid),
            )

    def test_loads_files_converted_to_windows_line_endings(self):
        with tempfile.TemporaryDirectory() as temp:
            model.save_models(self.models, Path(temp))
            for path in Path(temp).iterdir():
                path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
            self.assertEqual(set(model.load_models(Path(temp))), {"guests", "low", "high"})


    def test_final_models_use_all_rows_for_the_given_rounds(self):
        frame = pd.concat([self.train, self.valid], ignore_index=True)
        final = model.train_final(frame, {"guests": 12, "low": 7, "high": 9})
        self.assertEqual({name: booster.num_trees() for name, booster in final.items()},
                         {"guests": 12, "low": 7, "high": 9})


class PredictFrameTest(unittest.TestCase):
    def test_output_is_ordered_clipped_and_integer(self):
        top = config.MAX_GUESTS_PER_DAY
        models = {
            "guests": Constant([-5.0, 100.4, top + 50.0]),
            "low": Constant([-20.0, 130.0, 10.0]),
            "high": Constant([-30.0, 90.0, top + 90.0]),
        }
        frame = synthetic_frame(3, 3).set_axis([5, 6, 7])
        result = model.predict_frame(models, frame)
        self.assertEqual(result.to_dict("list"),
                         {"guests": [0, 100, top], "low": [0, 100, 10], "high": [0, 100, top]})
        self.assertEqual(list(result.index), [5, 6, 7])
        self.assertTrue(all(pd.api.types.is_integer_dtype(kind) for kind in result.dtypes))


class LoadTest(unittest.TestCase):
    def test_missing_model_says_how_to_build_it(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(FileNotFoundError, "python -m src.evaluate"):
                model.load_models(Path(temp))


class ForecastTest(unittest.TestCase):
    def setUp(self):
        models = {name: mock.Mock(predict=lambda frame: frame["booked_guests_so_far"].to_numpy())
                  for name in ("guests", "low", "high")}
        self.features = self.patch("build_features", side_effect=fake_features)
        self.weather = self.patch("get_weather", return_value=WEATHER)
        self.patch("load_models", return_value=models)
        self.patch("load_history", return_value=pd.DataFrame(
            {"date": pd.to_datetime(["2026-11-01"]), "total_guests": [111]}))

    def patch(self, name: str, **kwargs) -> mock.Mock:
        patcher = mock.patch.object(model, name, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def built_days(self) -> list[dict]:
        return self.features.call_args.args[0]

    def test_predict_passes_inputs_to_features(self):
        day = date.today()
        self.assertEqual(model.predict(day, 40, True), {"guests": 40, "low": 40, "high": 40})
        self.assertEqual(self.built_days(), [{
            "date": day, "is_event": True, "temp_c": 10.0, "rain_mm": 0.0,
            "days_ahead": 0, "booked_guests_so_far": 40}])
        self.assertEqual(self.features.call_args.args[1], {date(2026, 11, 1): 111})
        self.weather.assert_called_once_with(day)

    def test_days_ahead_default_comes_from_the_date(self):
        for offset, expected in ((-3, 0), (0, 0), (3, 3), (7, 7)):
            model.predict(date.today() + timedelta(offset), 10)
            self.assertEqual(self.built_days()[0]["days_ahead"], expected, offset)

    def test_explicit_days_ahead_and_weather_are_used(self):
        model.predict(date.today(), 10, days_ahead=3, weather={"temp_c": 25.0, "rain_mm": 4.0})
        self.assertEqual(self.built_days()[0]["days_ahead"], 3)
        self.assertEqual(self.built_days()[0]["rain_mm"], 4.0)
        self.weather.assert_not_called()

    def test_dates_beyond_a_week_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "next 7 days"):
            model.predict(date.today() + timedelta(8), 10)

    def test_days_ahead_outside_the_evaluated_range_is_rejected(self):
        for days_ahead in (-1, 8):
            with self.assertRaises(ValueError):
                model.predict(date.today(), 10, days_ahead=days_ahead)

    def test_negative_reserved_guests(self):
        with self.assertRaises(ValueError):
            model.predict(date.today(), -1)

    def test_forecast_week(self):
        start = date.today()
        booked = {start + timedelta(n): 10 + n for n in range(8)}
        week = model.forecast_week(start, booked)
        self.assertEqual(list(week), [start + timedelta(n) for n in range(7)])
        self.assertEqual([day["guests"] for day in week.values()], list(range(10, 17)))
        self.assertEqual([day["days_ahead"] for day in self.built_days()], list(range(7)))
        self.assertFalse(any(day["is_event"] for day in self.built_days()))

    def test_forecast_week_missing_day(self):
        start = date.today()
        booked = {start + timedelta(n): 10 for n in range(7) if n != 4}
        with self.assertRaisesRegex(ValueError, (start + timedelta(4)).isoformat()):
            model.forecast_week(start, booked)

    def test_forecast_week_negative_reserved_guests(self):
        start = date.today()
        booked = {start + timedelta(n): -1 if n == 6 else 10 for n in range(7)}
        with self.assertRaises(ValueError):
            model.forecast_week(start, booked)

    def test_forecast_week_cannot_start_after_today(self):
        start = date.today() + timedelta(1)
        booked = {start + timedelta(n): 10 for n in range(7)}
        with self.assertRaisesRegex(ValueError, "after today"):
            model.forecast_week(start, booked)

    def test_more_guests_than_the_restaurant_can_serve_are_rejected(self):
        limit = config.MAX_GUESTS_PER_DAY
        model.predict(date.today(), limit)
        with self.assertRaisesRegex(ValueError, str(limit)):
            model.predict(date.today(), limit + 1)
        booked = {date.today() + timedelta(n): limit + 1 if n == 2 else 10 for n in range(7)}
        with self.assertRaises(ValueError):
            model.forecast_week(date.today(), booked)


class WarningTest(unittest.TestCase):
    def setUp(self):
        curve = pd.DataFrame({"days_ahead": [0] * 101 + [7] * 101,
                              "guests_so_far": list(range(101)) + [n // 2 for n in range(101)]})
        history = pd.DataFrame({"date": [pd.Timestamp(date.today() - timedelta(1))]})
        for name, value in (("load_booking_curve", curve), ("load_history", history)):
            patcher = mock.patch.object(model, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_usual_bookings_and_fresh_history_give_no_warning(self):
        self.assertEqual(model.forecast_warnings(date.today(), 99), [])

    def test_unusually_large_bookings_warn_per_days_ahead(self):
        self.assertIn("99", model.forecast_warnings(date.today(), 100)[0])
        self.assertEqual(model.forecast_warnings(date.today(), 60), [])
        self.assertEqual(len(model.forecast_warnings(date.today() + timedelta(7), 60)), 1)

    def test_old_history_warns(self):
        self.assertEqual(model.forecast_warnings(date.today() + timedelta(7), 10), [])
        stale = pd.DataFrame({"date": [pd.Timestamp(date.today() - timedelta(20))]})
        with mock.patch.object(model, "load_history", return_value=stale):
            messages = model.forecast_warnings(date.today(), 10)
        self.assertEqual(len(messages), 1)
        self.assertIn("history", messages[0])


if __name__ == "__main__":
    unittest.main()
