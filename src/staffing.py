"""Phase 3 (Member 3): staff per shift (plan section 3.1).

The ratios are passed in or come from data/master/rules.csv (confirmed by the business), never
from this file. The planner passes unconfirmed demo ratios while rules.csv has only its header
(src/shifts.py). Rules used: guests_per_server, pizzas_per_cook_hour, drinks_per_bar_staff.
"""
import math

from src.master import load_rules, require


def plan_staff(guests: int, pizzas_per_peak_hour: int, drinks: int,
               rules: dict[str, float] | None = None) -> dict[str, int]:
    """Return {"service": int, "kitchen": int, "bar": int}. Rounds up."""
    if min(guests, pizzas_per_peak_hour, drinks) < 0:
        raise ValueError("guests, pizzas_per_peak_hour and drinks must not be negative")
    rules = load_rules() if rules is None else rules
    require(rules, "guests_per_server", "pizzas_per_cook_hour", "drinks_per_bar_staff")
    return {
        "service": _people(guests, rules["guests_per_server"]),
        "kitchen": _people(pizzas_per_peak_hour, rules["pizzas_per_cook_hour"]),
        "bar": _people(drinks, rules["drinks_per_bar_staff"]),
    }


def _people(demand: float, per_person: float) -> int:
    return math.ceil(round(demand / per_person, 6))  # round() hides float noise


def describe(shift: str, staff: dict[str, int]) -> str:
    return f"{shift}: {staff['service']} service, {staff['kitchen']} kitchen, {staff['bar']} bar"
