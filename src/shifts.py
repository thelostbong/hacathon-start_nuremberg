"""Staff for the lunch and dinner shift (docs/phase3_interfaces.md, "Staffing assumptions").

data/demo/staffing_demo.csv holds demo values that no business has confirmed. Its staffing ratios
are used only while data/master/rules.csv has nothing but its header. The shift and peak-hour
shares always come from it.
"""
import math
from dataclasses import dataclass
from pathlib import Path

from src.config import DATA_DIR, MASTER_DIR
from src.master import MissingDataError, has_only_header, load_rules, read_rows, require
from src.staffing import plan_staff

DEMO_PATH = DATA_DIR / "demo" / "staffing_demo.csv"
RATIOS = ("guests_per_server", "pizzas_per_cook_hour", "drinks_per_bar_staff")
SHARES = ("lunch_share", "peak_hour_share")


@dataclass(frozen=True)
class Assumptions:
    rules: dict[str, float]  # the three ratios plan_staff needs
    lunch_share: float
    peak_hour_share: float
    ratios_confirmed: bool  # True only when the ratios come from data/master/rules.csv


def load_assumptions(rules_path: Path | None = None, demo_path: Path | None = None) -> Assumptions:
    """A partly filled or bad rules.csv raises MissingDataError instead of using demo ratios."""
    rules_path = MASTER_DIR / "rules.csv" if rules_path is None else rules_path
    demo = _load_demo(DEMO_PATH if demo_path is None else demo_path)
    confirmed = not has_only_header(rules_path)
    source = load_rules(rules_path) if confirmed else demo
    require(source, *RATIOS)
    return Assumptions({name: source[name] for name in RATIOS},
                       demo["lunch_share"], demo["peak_hour_share"], confirmed)


def _load_demo(path: Path) -> dict[str, float]:
    values: dict[str, float] = {}
    for line, row in read_rows(path, ("rule", "value", "unit")):
        name = (row["rule"] or "").strip()
        if None in row or name not in RATIOS + SHARES or name in values:
            raise MissingDataError(f"{path} row {line}: rule '{name}' is unknown, repeated or has extra cells")
        try:
            values[name] = float(row["value"] or "")
        except ValueError as error:
            raise MissingDataError(f"{path}: rule '{name}' is not a number: {row['value']!r}") from error
    require(values, *RATIOS, *SHARES)  # all present, finite and above 0
    for name in SHARES:
        if values[name] >= 1:
            raise MissingDataError(f"{path}: rule '{name}' must be between 0 and 1, got {values[name]}")
    return values


def plan_day_staff(guests: int, pizzas: int, drinks: int,
                   assumptions: Assumptions) -> dict[str, dict[str, int]]:
    """Return {"Lunch": {"service", "kitchen", "bar"}, "Dinner": {...}} from one day's totals."""
    if min(guests, pizzas, drinks) < 0:  # checked here: rounding up would turn -0.3 into 0
        raise ValueError("guests, pizzas and drinks must not be negative")
    shares = {"Lunch": assumptions.lunch_share, "Dinner": 1 - assumptions.lunch_share}
    peak = assumptions.peak_hour_share
    return {shift: plan_staff(_round_up(guests * share), _round_up(pizzas * share * peak),
                              _round_up(drinks * share * peak), assumptions.rules)
            for shift, share in shares.items()}


def _round_up(demand: float) -> int:
    return math.ceil(round(demand, 6))  # round() hides float noise
