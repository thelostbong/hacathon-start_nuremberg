"""Download the real inputs for Nuremberg into data/raw/. No API key needed.

Run from the project root: python -m src.external_data
"""
import csv
import json
from datetime import timedelta
from urllib.parse import urlencode
from urllib.request import urlopen

from src.config import HISTORY_END, HISTORY_START, LATITUDE, LONGITUDE, RAW_DIR, SCHOOL_HOLIDAY_UNTIL


def _get_json(url: str, params: dict):
    with urlopen(f"{url}?{urlencode(params)}", timeout=60) as response:
        return json.load(response)


def _write(name: str, header: list[str], rows: list) -> None:
    with (RAW_DIR / name).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)
    print(f"data/raw/{name}: {len(rows)} rows")


def fetch_weather() -> None:
    daily = _get_json(
        "https://archive-api.open-meteo.com/v1/archive",
        {
            "latitude": LATITUDE,
            "longitude": LONGITUDE,
            "start_date": HISTORY_START.isoformat(),
            "end_date": HISTORY_END.isoformat(),
            "daily": "temperature_2m_max,rain_sum",
            "timezone": "Europe/Berlin",
        },
    )["daily"]
    rows = list(zip(daily["time"], daily["temperature_2m_max"], daily["rain_sum"]))
    missing = [day for day, temp, rain in rows if temp is None or rain is None]
    if missing:
        raise ValueError(f"Open-Meteo has no weather for {len(missing)} days, first: {missing[0]}")
    _write("weather.csv", ["date", "temp_c", "rain_mm"], rows)


def fetch_school_holidays() -> None:
    periods = []
    start = HISTORY_START
    # The API limits the length of one request, so ask in chunks of under three years.
    while start <= SCHOOL_HOLIDAY_UNTIL:
        end = min(start + timedelta(days=1000), SCHOOL_HOLIDAY_UNTIL)
        periods += _get_json(
            "https://openholidaysapi.org/SchoolHolidays",
            {
                "countryIsoCode": "DE",
                "subdivisionCode": "DE-BY",
                "languageIsoCode": "EN",
                "validFrom": start.isoformat(),
                "validTo": end.isoformat(),
            },
        )
        start = end + timedelta(days=1)
    rows = sorted({(p["startDate"], p["endDate"], p["name"][0]["text"]) for p in periods})
    if not rows:
        raise ValueError("OpenHolidays returned no school holidays")
    _write("school_holidays.csv", ["start_date", "end_date", "name"], rows)


if __name__ == "__main__":
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    fetch_weather()
    fetch_school_holidays()
