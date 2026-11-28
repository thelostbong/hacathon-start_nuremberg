"""Phase 2: the weather of one day from the history, the Open-Meteo forecast or typical values."""
import logging
from datetime import date
from functools import lru_cache
from http.client import HTTPException

import pandas as pd

from src.config import LATITUDE, LONGITUDE, RAW_DIR
from src.external_data import _get_json

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
FORECAST_DAYS_AHEAD = 15

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _weather_history() -> pd.DataFrame:
    """Observed weather, indexed by date. Callers must not change the frame."""
    return pd.read_csv(RAW_DIR / "weather.csv", parse_dates=["date"], index_col="date")


def _result(temp_c: float, rain_mm: float, source: str) -> dict:
    return {"temp_c": float(temp_c), "rain_mm": float(rain_mm), "source": source}


def _typical(day: date) -> dict:
    history = _weather_history()
    month = history[history.index.month == day.month]
    return _result(month["temp_c"].median(), month["rain_mm"].mean(), "typical")


def _forecast(day: date) -> dict:
    # shortcut: _get_json waits up to 60 s, pass a shorter timeout if the dashboard feels stuck
    daily = _get_json(FORECAST_URL, {
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "start_date": day.isoformat(),
        "end_date": day.isoformat(),
        "daily": "temperature_2m_max,rain_sum,showers_sum",
        "timezone": "Europe/Berlin",
    })["daily"]
    # The forecast API splits what the historical rain_sum counts into rain and showers.
    rain = float(daily["rain_sum"][0]) + float(daily["showers_sum"][0])
    return _result(daily["temperature_2m_max"][0], round(rain, 2), "forecast")


def get_weather(day: date, today: date | None = None) -> dict:
    """Return temp_c, rain_mm and source: "history", "forecast" or "typical"."""
    history = _weather_history()
    stamp = pd.Timestamp(day)
    if stamp in history.index:
        return _result(history.at[stamp, "temp_c"], history.at[stamp, "rain_mm"], "history")
    if 0 <= (day - (today or date.today())).days <= FORECAST_DAYS_AHEAD:
        try:
            return _forecast(day)
        except (OSError, HTTPException, ValueError, KeyError, IndexError, TypeError) as error:
            logger.warning("No weather forecast for %s, using typical values: %r", day, error)
    return _typical(day)
