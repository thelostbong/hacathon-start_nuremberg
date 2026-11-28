"""Phase 2: feature columns, lag windows, holiday flags and the training frame."""
import math
import unittest
from datetime import date, timedelta

import pandas as pd

from src.config import SCHOOL_HOLIDAY_UNTIL
from src.data_loader import load_booking_curve, load_history
from src.features import FEATURE_COLUMNS, build_features, training_frame

TARGET = date(2026, 3, 18)  # a Wednesday without holidays


def day_input(day: date = TARGET, **changes) -> dict:
    return {"date": day, "is_event": False, "temp_c": 12.5, "rain_mm": 0.4,
            "days_ahead": 3, "booked_guests_so_far": 40, **changes}


def past(offsets, value=lambda n: n) -> dict[date, int]:
    """History keyed by 'days before TARGET'."""
    return {TARGET - timedelta(n): value(n) for n in offsets}


class BuildFeaturesTest(unittest.TestCase):
    def test_columns_values_and_input_order(self):
        later = TARGET + timedelta(1)
        frame = build_features([day_input(later, is_event=True), day_input()], {})
        self.assertEqual(list(frame.columns), FEATURE_COLUMNS)
        self.assertEqual(FEATURE_COLUMNS, [
            "weekday", "month", "day_of_year", "is_public_holiday", "is_day_before_holiday",
            "is_school_holiday", "is_event", "temp_c", "rain_mm", "days_ahead",
            "booked_guests_so_far", "same_weekday_mean", "recent_mean"])
        self.assertEqual(list(frame["weekday"]), [3, 2])
        self.assertEqual(list(frame["is_event"]), [1, 0])
        row = frame.iloc[1]
        self.assertEqual((row["month"], row["day_of_year"], row["days_ahead"]), (3, 77, 3))
        self.assertEqual((row["temp_c"], row["rain_mm"], row["booked_guests_so_far"]), (12.5, 0.4, 40))

    def test_lag_windows(self):
        row = build_features([day_input()], past(range(1, 50))).iloc[0]
        self.assertEqual(row["same_weekday_mean"], (14 + 21 + 28 + 35) / 4)
        self.assertEqual(row["recent_mean"], sum(range(8, 36)) / 28)

    def test_missing_days_are_skipped(self):
        row = build_features([day_input()], past((9, 21, 35))).iloc[0]
        self.assertEqual(row["same_weekday_mean"], 28)
        self.assertEqual(row["recent_mean"], (9 + 21 + 35) / 3)

    def test_no_history_gives_nan(self):
        row = build_features([day_input()], {}).iloc[0]
        self.assertTrue(math.isnan(row["same_weekday_mean"]))
        self.assertTrue(math.isnan(row["recent_mean"]))

    def test_no_leakage_from_the_last_seven_days_or_later(self):
        history = past(range(-10, 50), lambda n: 100 + n)
        changed = {day: (9999 if day >= TARGET - timedelta(7) else v) for day, v in history.items()}
        self.assertNotEqual(history, changed)
        pd.testing.assert_frame_equal(build_features([day_input()], history),
                                      build_features([day_input()], changed))

    def test_holiday_flags(self):
        days = [date(2026, 4, 30), date(2026, 5, 1), date(2026, 8, 12), TARGET]
        frame = build_features([day_input(d) for d in days], {})
        self.assertEqual(list(frame["is_public_holiday"]), [0, 1, 0, 0])
        self.assertEqual(list(frame["is_day_before_holiday"]), [1, 0, 0, 0])
        self.assertEqual(list(frame["is_school_holiday"]), [0, 0, 1, 0])

    def test_date_after_known_school_holidays_is_rejected(self):
        build_features([day_input(SCHOOL_HOLIDAY_UNTIL)], {})
        with self.assertRaises(ValueError):
            build_features([day_input(SCHOOL_HOLIDAY_UNTIL + timedelta(1))], {})


class TrainingFrameTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.history = load_history()
        cls.frame = training_frame(cls.history, load_booking_curve())

    def test_shape_and_columns(self):
        extra = ["date", "total_guests", "reserved_guests", "showed_up", "walk_ins"]
        self.assertEqual(list(self.frame.columns), FEATURE_COLUMNS + extra)
        self.assertEqual(len(self.frame), 4 * len(self.history))
        self.assertTrue(pd.api.types.is_datetime64_any_dtype(self.frame["date"]))
        self.assertTrue(self.frame["date"].is_monotonic_increasing)
        self.assertEqual(sorted(self.frame["days_ahead"][:4]), [0, 1, 3, 7])

    def test_booked_guests_ignore_what_is_only_known_after_the_day(self):
        history = self.history.head(1).assign(reservations_count=16, reserved_guests=60)
        curve = pd.DataFrame({"date": history["date"].iloc[0], "days_ahead": [7, 3, 1, 0],
                              "reservations_so_far": [7, 11, 14, 16], "guests_so_far": [20, 41, 55, 60]})
        later = history.assign(reservations_count=40, reserved_guests=120)
        for frame in (training_frame(history, curve), training_frame(later, curve)):
            frame = frame.sort_values("days_ahead", ascending=False)
            self.assertEqual(list(frame["booked_guests_so_far"]), [20, 41, 55, 60])

    def test_event_flag_and_targets_match_history(self):
        same_day = self.frame[self.frame["days_ahead"] == 0]
        self.assertEqual(list(same_day["is_event"]), list((self.history["local_event"] != "").astype(int)))
        for column in ("total_guests", "reserved_guests", "showed_up", "walk_ins"):
            self.assertEqual(list(same_day[column]), list(self.history[column]), column)
        self.assertEqual(list(same_day["booked_guests_so_far"]), list(same_day["reserved_guests"]))

    def test_calendar_flags_agree_with_the_generated_history(self):
        same_day = self.frame[self.frame["days_ahead"] == 0]
        for column in ("is_public_holiday", "is_school_holiday"):
            self.assertEqual(list(same_day[column]), list(self.history[column]), column)


if __name__ == "__main__":
    unittest.main()
