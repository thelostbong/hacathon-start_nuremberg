"""Phase 3 test scenarios and sanity checks (plan section 3, Members 1 and 2).

Run from the project root: python -m src.phase3_report   # writes docs/phase3_results.md

The weather and booked guests of each scenario are chosen inputs, not observations.
"""
from datetime import date

from src.config import ROOT
from src.data_loader import load_master
from src.inventory import load_inventory, load_suppliers
from src.planner import plan_week, prep_summary, staff_lines, typical_bookings
from src.prep import historical_pizzas_per_guest

REPORT_PATH = ROOT / "docs" / "phase3_results.md"
DRY = {"temp_c": 6.0, "rain_mm": 0.0, "source": "scenario"}
RAINY = {"temp_c": 6.0, "rain_mm": 12.0, "source": "scenario"}

SCENARIOS = {
    "Busy Saturday": {"today": date(2026, 12, 5), "booked": 120, "event": True, "weather": DRY},
    "Rainy Monday": {"today": date(2026, 11, 30), "booked": 25, "event": False, "weather": RAINY},
    "Public holiday (25 December)": {"today": date(2026, 12, 25), "booked": 60, "event": False, "weather": DRY},
    "Empty stock": {"today": date(2026, 11, 30), "booked": 60, "event": False, "weather": DRY, "empty": True},
}


def run_scenario(name: str) -> dict:
    """Plan a week that starts on the scenario day. The other days use typical bookings."""
    scenario = SCENARIOS[name]
    today = scenario["today"]
    bookings = {**typical_bookings(today), today: scenario["booked"]}
    inventory = None
    if scenario.get("empty"):
        inventory = {item: {**row, "stock": 0.0} for item, row in load_inventory().items()}
    return plan_week(
        today, bookings, {today} if scenario["event"] else set(), [],
        weather=lambda day: scenario["weather"], warn=lambda day, booked, offset: [],
        inventory=inventory,
    )


def sanity_checks(plan: dict) -> dict[str, bool]:
    """Relations every plan must satisfy, whatever the forecast says."""
    suppliers, rate = load_suppliers(), historical_pizzas_per_guest()
    lines = [line for group in plan["orders"].values() for line in group]
    menu = load_master("menu")
    pizzas = set(menu.loc[menu["category"] == "pizza", "item"])
    return {
        "every forecast keeps low <= expected <= upper": all(
            d["forecast"]["low"] <= d["forecast"]["guests"] <= d["forecast"]["high"] for d in plan["days"]),
        "dough balls match guests x pizzas per guest (within 1)": all(
            abs(sum(d["expected"]["pizzas"].values()) - d["forecast"]["guests"] * rate) <= 1
            for d in plan["days"]),
        "prep lists only menu pizzas": all(set(d["expected"]["pizzas"]) == pizzas for d in plan["days"]),
        "a busy day never needs fewer staff": all(
            d["busy"]["staff"][shift][role] >= d["expected"]["staff"][shift][role]
            for d in plan["days"] for shift in ("Lunch", "Dinner") for role in ("service", "kitchen", "bar")),
        "every order covers its shortfall and the supplier minimum": all(
            line["quantity"] >= line["shortfall"]
            and line["quantity"] >= suppliers[line["ingredient"]]["min_order"] for line in lines),
        "no order is needed before it can arrive": all(
            line["needed_from"] >= line["lead_time_days"] for line in lines),
        "one email draft per ordering supplier": set(plan["emails"]) == set(plan["orders"]),
    }


def _section(name: str, plan: dict) -> list[str]:
    scenario, day = SCENARIOS[name], plan["days"][0]
    forecast = day["forecast"]
    colours = list(plan["status"].values())
    rows = [
        f"## {name}", "",
        f"Inputs: {day['date']:%A %d %B %Y}, {scenario['booked']} guests booked, "
        f"{scenario['weather']['rain_mm']:g} mm rain, local event: {'yes' if scenario['event'] else 'no'}"
        + (", all stock set to zero." if scenario.get("empty") else "."), "",
        f"- Forecast: {forecast['guests']} guests (range {forecast['low']} to {forecast['high']})",
        f"- Prep: {prep_summary(day)}",
        *[f"- {line}" for line in staff_lines(day)],
        f"- Stock over 7 days: {colours.count('red')} red, {colours.count('yellow')} yellow, "
        f"{colours.count('green')} green; {len(plan['late'])} shortages before delivery",
        f"- Orders: {sum(map(len, plan['orders'].values()))} lines to {len(plan['orders'])} suppliers",
        "", "| Check | Result |", "| --- | --- |",
    ]
    rows += [f"| {check} | {'pass' if ok else '**FAIL**'} |" for check, ok in sanity_checks(plan).items()]
    return rows + [""]


def build_report() -> str:
    assumptions = load_assumptions_note()
    lines = [
        "# Phase 3 test results", "",
        "Written by `python -m src.phase3_report`. Do not edit by hand.", "",
        "**Restaurant history, menu, stock and suppliers are synthetic or made-up demo data.** "
        "Scenario weather and bookings are chosen inputs. " + assumptions, "",
        "These results show that the parts work together and keep basic relations. They are not "
        "evidence of forecast accuracy (see [evaluation.md](evaluation.md)).", "",
    ]
    for name in SCENARIOS:
        lines += _section(name, run_scenario(name))
    return "\n".join(lines)


def load_assumptions_note() -> str:
    from src.shifts import load_assumptions

    if load_assumptions().ratios_confirmed:
        return "Staffing ratios come from `data/master/rules.csv`; the shift split is a demo value."
    return "Staffing ratios and the shift split are unconfirmed demo values."


if __name__ == "__main__":
    REPORT_PATH.write_text(build_report(), encoding="utf-8")
    print(f"wrote {REPORT_PATH}")
