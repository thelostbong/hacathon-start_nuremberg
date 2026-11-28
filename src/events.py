"""Nuremberg events for the synthetic data.

The dates follow simple rules that only approximate the real calendar, and football match
days are simulated. Check official dates before using them for real planning.
"""
from datetime import date, timedelta

from dateutil.easter import easter

FRIDAY, SATURDAY = 4, 5

# How strongly each event changes demand in the synthetic data.
EVENT_EFFECT = {
    "christmas_market": 1.15,
    "spring_folk_festival": 1.05,
    "autumn_folk_festival": 1.06,
    "bardentreffen": 1.30,
    "old_town_festival": 1.12,
    "rock_im_park": 1.10,
    "football_match": 1.12,
}


def _first_weekday(year: int, month: int, weekday: int) -> date:
    first = date(year, month, 1)
    return first + timedelta((weekday - first.weekday()) % 7)


def _last_weekday(year: int, month: int, weekday: int) -> date:
    last = date(year, month + 1, 1) - timedelta(1)
    return last - timedelta((last.weekday() - weekday) % 7)


def _periods(year: int) -> list[tuple[str, date, date]]:
    """Return (event, first day, last day). Earlier entries win when two overlap."""
    christmas_eve = date(year, 12, 24)
    first_advent = christmas_eve - timedelta((christmas_eve.weekday() + 1) % 7 + 21)
    spring = easter(year) - timedelta(1)
    autumn = _last_weekday(year, 8, FRIDAY)
    barden = _last_weekday(year, 7, FRIDAY)
    rock = _first_weekday(year, 6, FRIDAY)
    old_town = _first_weekday(year, 9, FRIDAY) + timedelta(14)
    return [
        ("bardentreffen", barden, barden + timedelta(2)),
        ("rock_im_park", rock, rock + timedelta(2)),
        ("spring_folk_festival", spring, spring + timedelta(15)),
        ("autumn_folk_festival", autumn, autumn + timedelta(16)),
        ("old_town_festival", old_town, old_town + timedelta(13)),
        ("christmas_market", first_advent - timedelta(2), christmas_eve),
    ]


def local_event(day: date) -> str:
    """Return the event name for a day, or an empty string."""
    for name, first, last in _periods(day.year):
        if first <= day <= last:
            return name
    in_football_season = day.month >= 8 or day.month <= 5
    if day.weekday() == SATURDAY and in_football_season and day.isocalendar().week % 2 == 0:
        return "football_match"
    return ""
