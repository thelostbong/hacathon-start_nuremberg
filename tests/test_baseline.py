"""Phase 2: the baseline, checked against numbers computed by hand."""
import unittest

import numpy as np
import pandas as pd

from src.baseline import Baseline


def frame(rows: list[tuple]) -> pd.DataFrame:
    columns = ["weekday", "days_ahead", "booked_guests_so_far", "reserved_guests", "showed_up", "walk_ins"]
    return pd.DataFrame(rows, columns=columns)


TRAIN = frame([
    # Monday: 100 reserved, 80 showed up, 10 walk-ins
    (0, 7, 40, 100, 80, 10),
    (0, 0, 100, 100, 80, 10),
    # Friday: 300 reserved, 280 showed up, 30 walk-ins
    (4, 7, 120, 300, 280, 30),
    (4, 0, 300, 300, 280, 30),
    # second Monday: 100 reserved, 90 showed up, 20 walk-ins
    (0, 7, 40, 100, 90, 20),
    (0, 0, 100, 100, 90, 20),
])


class FitTest(unittest.TestCase):
    def test_fit_uses_ratios_of_sums_and_weekday_means(self):
        model = Baseline.fit(TRAIN)
        self.assertAlmostEqual(model.show_up_rate, 450 / 500)
        self.assertEqual(model.walk_ins_by_weekday, {0: 15.0, 4: 30.0})
        self.assertEqual(sorted(model.pickup_by_days_ahead), [0, 7])
        self.assertAlmostEqual(model.pickup_by_days_ahead[7], 200 / 500)
        self.assertAlmostEqual(model.pickup_by_days_ahead[0], 1.0)

    def test_fit_rejects_a_days_ahead_without_any_bookings(self):
        with self.assertRaises(ValueError):
            Baseline.fit(frame([(0, 7, 0, 100, 80, 10), (0, 0, 100, 100, 80, 10)]))


class PredictTest(unittest.TestCase):
    model = Baseline(show_up_rate=0.9, walk_ins_by_weekday={0: 15.0, 4: 30.0},
                     pickup_by_days_ahead={7: 0.4, 3: 0.6, 1: 0.8, 0: 1.0})

    def predict(self, weekday: int, days_ahead: int, booked: int) -> float:
        return self.model.predict(frame([(weekday, days_ahead, booked, 0, 0, 0)]))[0]

    def test_day_zero_is_the_plan_baseline(self):
        self.assertAlmostEqual(self.predict(0, 0, 100), 100 * 0.9 + 15)

    def test_earlier_bookings_are_scaled_up_by_the_pickup(self):
        self.assertAlmostEqual(self.predict(4, 7, 40), 40 / 0.4 * 0.9 + 30)

    def test_pickup_is_interpolated_between_known_days(self):
        self.assertAlmostEqual(self.predict(0, 2, 70), 70 / 0.7 * 0.9 + 15)
        self.assertAlmostEqual(self.predict(0, 5, 50), 50 / 0.5 * 0.9 + 15)

    def test_more_than_seven_days_ahead_uses_seven(self):
        self.assertAlmostEqual(self.predict(0, 12, 40), self.predict(0, 7, 40))

    def test_returns_one_value_per_row_in_input_order(self):
        result = self.model.predict(frame([(4, 0, 200, 0, 0, 0), (0, 0, 100, 0, 0, 0)]))
        self.assertIsInstance(result, np.ndarray)
        np.testing.assert_allclose(result, [210.0, 105.0])

    def test_unknown_weekday_raises_instead_of_returning_nan(self):
        with self.assertRaises(ValueError):
            self.predict(2, 0, 100)


if __name__ == "__main__":
    unittest.main()
