"""Phase 2: weather from the history, the forecast API or typical values. No network."""
import unittest
from datetime import date, timedelta
from unittest.mock import patch
from urllib.error import URLError

import pandas as pd

from src.config import HISTORY_END, LATITUDE, LONGITUDE, RAW_DIR
from src.weather import get_weather

TODAY = date(2026, 11, 28)


def response(temp=7.5, rain=1.2, showers=0.3) -> dict:
    return {"daily": {"temperature_2m_max": [temp], "rain_sum": [rain], "showers_sum": [showers]}}


def typical(month: int) -> dict:
    table = pd.read_csv(RAW_DIR / "weather.csv", parse_dates=["date"])
    rows = table[table["date"].dt.month == month]
    return {"temp_c": float(rows["temp_c"].median()), "rain_mm": float(rows["rain_mm"].mean()),
            "source": "typical"}


@patch("src.weather._get_json")
class GetWeatherTest(unittest.TestCase):
    def test_history_day_needs_no_request(self, fetch):
        result = get_weather(date(2023, 11, 1), today=TODAY)
        self.assertEqual(result, {"temp_c": 15.4, "rain_mm": 1.8, "source": "history"})
        fetch.assert_not_called()

    def test_forecast_adds_showers_to_rain(self, fetch):
        fetch.return_value = response()
        day = TODAY + timedelta(1)
        self.assertEqual(get_weather(day, today=TODAY),
                         {"temp_c": 7.5, "rain_mm": 1.5, "source": "forecast"})
        url, params = fetch.call_args.args
        self.assertEqual(url, "https://api.open-meteo.com/v1/forecast")
        self.assertEqual(params, {
            "latitude": LATITUDE, "longitude": LONGITUDE,
            "start_date": day.isoformat(), "end_date": day.isoformat(),
            "daily": "temperature_2m_max,rain_sum,showers_sum", "timezone": "Europe/Berlin"})

    def test_forecast_covers_today_to_fifteen_days(self, fetch):
        fetch.return_value = response()
        for ahead in (0, 15):
            self.assertEqual(get_weather(TODAY + timedelta(ahead), today=TODAY)["source"], "forecast")

    def test_outside_the_forecast_window_is_typical(self, fetch):
        too_far = TODAY + timedelta(16)
        self.assertEqual(get_weather(too_far, today=TODAY), typical(too_far.month))
        past_gap = HISTORY_END + timedelta(1)
        self.assertEqual(get_weather(past_gap, today=past_gap + timedelta(1)), typical(past_gap.month))
        fetch.assert_not_called()

    def test_failed_request_warns_and_is_typical(self, fetch):
        day = TODAY + timedelta(1)
        for failure in (URLError("offline"), TimeoutError(), ValueError("not JSON")):
            fetch.side_effect = failure
            with self.assertLogs("src.weather", "WARNING"):
                self.assertEqual(get_weather(day, today=TODAY), typical(day.month))

    def test_unusable_response_warns_and_is_typical(self, fetch):
        day = TODAY + timedelta(1)
        empty = {"daily": {"temperature_2m_max": [], "rain_sum": [], "showers_sum": []}}
        for bad in ({}, {"daily": None}, response(temp=None), response(showers=None), empty):
            fetch.return_value = bad
            with self.assertLogs("src.weather", "WARNING"):
                self.assertEqual(get_weather(day, today=TODAY), typical(day.month), bad)


if __name__ == "__main__":
    unittest.main()
