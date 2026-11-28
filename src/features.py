"""Phase 2 (Member 1): calendar, weather, holiday, event, booking, lag and rolling features."""
import csv
from datetime import date, timedelta
from functools import lru_cache

import holidays
import pandas as pd

from src.config import RAW_DIR, SCHOOL_HOLIDAY_UNTIL, STATE

FEATURE_COLUMNS = [
    "weekday", "month", "day_of_year", "is_public_holiday", "is_day_before_holiday",
    "is_school_holiday", "is_event", "temp_c", "rain_mm", "days_ahead",
    "booked_guests_so_far", "same_weekday_mean", "recent_mean",
]
TARGET_COLUMNS = ["total_guests", "reserved_guests", "showed_up", "walk_ins"]

# Lags start at 8 days, so a forecast made 7 days ahead never reads an unknown day.
SAME_WEEKDAY_LAGS = (14, 21, 28, 35)
RECENT_LAGS = range(8, 36)


@lru_cache(maxsize=1)
def _school_holidays() -> frozenset[date]:
    days = set()
    with (RAW_DIR / "school_holidays.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            day, last = date.fromisoformat(row["start_date"]), date.fromisoformat(row["end_date"])
            while day <= last:
                days.add(day)
                day += timedelta(1)
    return frozenset(days)


def _lag_mean(day: date, lags: tuple[int, ...] | range, history: dict[date, int]) -> float:
    values = [history[past] for lag in lags if (past := day - timedelta(lag)) in history]
    return sum(values) / len(values) if values else float("nan")


def _feature_row(item: dict, history: dict[date, int], public: holidays.HolidayBase) -> dict:
    day = item["date"]
    if day > SCHOOL_HOLIDAY_UNTIL:
        raise ValueError(f"School holidays are only known until {SCHOOL_HOLIDAY_UNTIL}, got {day}")
    return {
        "weekday": day.weekday(),
        "month": day.month,
        "day_of_year": day.timetuple().tm_yday,
        "is_public_holiday": int(day in public),
        "is_day_before_holiday": int(day + timedelta(1) in public),
        "is_school_holiday": int(day in _school_holidays()),
        "is_event": int(item["is_event"]),
        "temp_c": item["temp_c"],
        "rain_mm": item["rain_mm"],
        "days_ahead": item["days_ahead"],
        "booked_guests_so_far": item["booked_guests_so_far"],
        "same_weekday_mean": _lag_mean(day, SAME_WEEKDAY_LAGS, history),
        "recent_mean": _lag_mean(day, RECENT_LAGS, history),
    }


def build_features(days: list[dict], history: dict[date, int]) -> pd.DataFrame:
    """One feature row per input day, in input order. Lags only read days 8 or more days earlier."""
    public = holidays.Germany(subdiv=STATE)  # loads each year when first asked
    return pd.DataFrame([_feature_row(item, history, public) for item in days], columns=FEATURE_COLUMNS)


def training_frame(history: pd.DataFrame, booking_curve: pd.DataFrame) -> pd.DataFrame:
    """One row per day and days_ahead: the features plus the targets and baseline inputs."""
    rows = booking_curve.merge(history, on="date", validate="many_to_one")
    rows = rows.sort_values(["date", "days_ahead"], ascending=[True, False], ignore_index=True)
    # Assumes early and late bookings have the same average party size.
    booked = (rows["reserved_guests"] * rows["reservations_so_far"] / rows["reservations_count"]).round()
    days = [
        {"date": day, "is_event": event != "", "temp_c": temp, "rain_mm": rain,
         "days_ahead": ahead, "booked_guests_so_far": guests}
        for day, event, temp, rain, ahead, guests in zip(
            rows["date"].dt.date, rows["local_event"], rows["temp_c"], rows["rain_mm"],
            rows["days_ahead"], booked.astype(int))
    ]
    actuals = dict(zip(history["date"].dt.date, history["total_guests"]))
    return pd.concat([build_features(days, actuals), rows[["date", *TARGET_COLUMNS]]], axis=1)
