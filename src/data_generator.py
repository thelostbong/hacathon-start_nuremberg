"""Phase 1: synthetic history built on real Nuremberg weather and holidays.

Run from the project root: python -m src.data_generator
"""
import csv
import random
from datetime import date, timedelta

from src.config import (
    GENERATED_DIR, HISTORY_END, HISTORY_START, MAX_GUESTS_PER_DAY, RANDOM_SEED, RAW_DIR, STATE,
)
from src.events import EVENT_EFFECT, local_event

WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
BASE_GUESTS = (78, 82, 92, 108, 148, 165, 118)  # Monday first
MONTH_EFFECT = (0.82, 0.88, 0.95, 1.00, 1.08, 1.12, 1.15, 1.06, 1.06, 0.99, 0.94, 1.10)
SEASONS = {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
           6: "summer", 7: "summer", 8: "summer", 9: "autumn", 10: "autumn", 11: "autumn"}

YEARLY_GROWTH = 0.04
RESERVED_SHARE = 0.62
HEAVY_RAIN_MM = 15.0
BOOKED_BY_DAYS_AHEAD = {7: (0.35, 0.55), 3: (0.62, 0.78), 1: (0.84, 0.95), 0: (1.0, 1.0)}


def _read_raw(name: str) -> list[dict]:
    with (RAW_DIR / name).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _school_holidays() -> set[date]:
    days = set()
    for row in _read_raw("school_holidays.csv"):
        day, last = date.fromisoformat(row["start_date"]), date.fromisoformat(row["end_date"])
        while day <= last:
            days.add(day)
            day += timedelta(1)
    return days


def _demand(day: date, weather: dict, flags: dict, rng: random.Random) -> float:
    """Expected guests before the split into reservations and walk-ins."""
    years = (day - HISTORY_START).days / 365
    demand = BASE_GUESTS[day.weekday()] * MONTH_EFFECT[day.month - 1] * (1 + YEARLY_GROWTH * years)
    if flags["public_holiday"]:
        demand *= 1.18
    elif flags["day_before_holiday"]:
        demand *= 1.10
    if flags["school_holiday"]:
        demand *= 0.94
    demand *= EVENT_EFFECT.get(flags["event"], 1.0)
    terrace_open = 4 <= day.month <= 9 and weather["temp_c"] >= 20 and weather["rain_mm"] < 1
    if terrace_open:
        demand *= 1.12
    return demand * rng.lognormvariate(0, 0.07)


def _guests(demand: float, rain_mm: float, rng: random.Random) -> dict:
    """Split demand into bookings, no-shows and walk-ins. Rain hits walk-ins hardest."""
    wet = min(rain_mm, HEAVY_RAIN_MM) / HEAVY_RAIN_MM
    reserved = round(demand * RESERVED_SHARE * (1 - 0.08 * wet) * rng.gauss(1, 0.05))
    party_size = min(4.5, max(2.5, rng.gauss(3.4, 0.35)))
    no_show_rate = 0.12 + 0.07 * wet + 0.05 * max(0.0, party_size - 3.4) + rng.gauss(0, 0.015)
    no_show_rate = min(0.28, max(0.04, no_show_rate))
    no_shows = sum(rng.random() < no_show_rate for _ in range(reserved))
    expected_walk_ins = demand * (1 - RESERVED_SHARE) * (1 - 0.50 * wet)
    walk_ins = max(0, round(rng.gauss(expected_walk_ins, expected_walk_ins ** 0.5)))
    showed_up = reserved - no_shows
    walk_ins = min(walk_ins, max(0, MAX_GUESTS_PER_DAY - showed_up))
    return {
        "reservations_count": max(1, round(reserved / party_size)),
        "reserved_guests": reserved,
        "no_shows": no_shows,
        "showed_up": showed_up,
        "walk_ins": walk_ins,
        "total_guests": showed_up + walk_ins,
    }


def _history_row(day: date, weather: dict, flags: dict, rng: random.Random) -> dict:
    guests = _guests(_demand(day, weather, flags, rng), weather["rain_mm"], rng)
    drinks_per_guest = 1.9 if weather["temp_c"] >= 25 else 1.7
    return {
        "date": day.isoformat(),
        "weekday": WEEKDAYS[day.weekday()],
        "month": day.month,
        "season": SEASONS[day.month],
        "is_public_holiday": int(flags["public_holiday"]),
        "is_school_holiday": int(flags["school_holiday"]),
        "local_event": flags["event"],
        "temp_c": weather["temp_c"],
        "rain_mm": weather["rain_mm"],
        **guests,
        "pizzas_sold": round(guests["total_guests"] * rng.gauss(0.72, 0.03)),
        "drinks_sold": round(guests["total_guests"] * rng.gauss(drinks_per_guest, 0.08)),
    }


def _party_sizes(guests: int, bookings: int, rng: random.Random) -> list[int]:
    """Spread the reserved guests over the bookings, one each first and the rest at random."""
    sizes = [0] * bookings
    for guest in range(guests):
        sizes[guest if guest < bookings else rng.randrange(bookings)] += 1
    return sizes


def _booking_rows(day: str, final_count: int, sizes: list[int], rng: random.Random) -> list[dict]:
    """Bookings and guests known 7, 3, 1 and 0 days ahead. The ranges never overlap, so both only grow."""
    rows = []
    for ahead, share in BOOKED_BY_DAYS_AHEAD.items():
        count = round(final_count * rng.uniform(*share))
        rows.append({"date": day, "days_ahead": ahead, "reservations_so_far": count,
                     "guests_so_far": sum(sizes[:count])})
    return rows


def generate(start: date, end: date, seed: int = 0) -> tuple[list[dict], list[dict]]:
    """Return (daily_history rows, booking_curve rows) with the columns in data/generated/."""
    import holidays  # imported here so the module loads without the package

    rng = random.Random(seed)
    weather = {
        row["date"]: {"temp_c": float(row["temp_c"]), "rain_mm": float(row["rain_mm"])}
        for row in _read_raw("weather.csv")
    }
    public = holidays.Germany(subdiv=STATE, years=range(start.year, end.year + 2))
    school = _school_holidays()
    history, curve = [], []
    for offset in range((end - start).days + 1):
        day = start + timedelta(offset)
        if day.isoformat() not in weather:
            raise ValueError(f"No weather for {day}. Run: python -m src.external_data")
        flags = {
            "public_holiday": day in public,
            "day_before_holiday": day + timedelta(1) in public,
            "school_holiday": day in school,
            "event": local_event(day),
        }
        row = _history_row(day, weather[day.isoformat()], flags, rng)
        history.append(row)
        # A separate generator, so party sizes do not change the rest of the history.
        party_rng = random.Random(f"{seed}:{row['date']}")
        sizes = _party_sizes(row["reserved_guests"], row["reservations_count"], party_rng)
        curve += _booking_rows(row["date"], row["reservations_count"], sizes, rng)
    return history, curve


def _write(name: str, rows: list[dict]) -> None:
    with (GENERATED_DIR / name).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"data/generated/{name}: {len(rows)} rows")


if __name__ == "__main__":
    history_rows, curve_rows = generate(HISTORY_START, HISTORY_END, RANDOM_SEED)
    _write("daily_history.csv", history_rows)
    _write("booking_curve.csv", curve_rows)
