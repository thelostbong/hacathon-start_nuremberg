"""Phase 3 (Member 3): 7-day needs vs stock (plan section 3.3).

Pass prep built from the UPPER forecast (high) so the order carries safety stock. A prep dict may
hold pizzas and drinks together: ingredient_needs() reads every item that has a recipe.

Day indexes count from today. Current stock and recorded deliveries are batches, used day by day,
the one that expires first being used first. A delivery arriving on day a is usable on days
a .. a + shelf life - 1. A missing quantity is ordered only if a new delivery (today + lead time)
can cover it within the ingredient's shelf life. A gap before that delivery is "late" and a
warning, because no new order can arrive in time. Orders below the supplier minimum are raised to it.

Temporary rule for existing stock: its arrival date is unknown, so its shelf life counts from
today and it can only be used on day indexes < shelf_life_days (0 means never). It may already
be older than that, so usable stock may be overestimated.
"""
import math

from src.data_loader import load_master
from src.prep import ingredient_needs

STOCK_AGE_NOTE = ("Stock arrival dates are unknown. All current stock was counted as received today, so any "
                  "of it may be older than counted and expire sooner.")

Deliveries = dict[str, list[tuple[float, int]]]  # {ingredient: [(quantity, day index), ...]}
Batch = tuple[int, int, float]  # (first usable day, first unusable day, quantity)


def load_inventory() -> dict[str, dict]:
    table = load_master("inventory")
    return {r.ingredient: {"stock": float(r.current_stock), "unit": r.unit,
                           "shelf_life_days": int(r.shelf_life_days)} for r in table.itertuples()}


def load_suppliers() -> dict[str, dict]:
    table = load_master("suppliers")
    return {r.ingredient: {"supplier": r.supplier, "lead_time_days": int(r.lead_time_days),
                           "min_order": float(r.min_order), "email": r.email} for r in table.itertuples()}


def _check_number(name: str, field: str, value: float) -> None:
    """A blank cell loads as nan, which would silently hide a shortage or a supplier minimum."""
    if not (math.isfinite(value) and value >= 0):
        raise ValueError(f"{name}: {field} must be a number of 0 or more, got {value}")


def _check_stock_row(name: str, row: dict) -> None:
    _check_number(name, "current_stock", row["stock"])
    _check_number(name, "shelf_life_days", row["shelf_life_days"])


def _check_deliveries(deliveries: Deliveries) -> None:
    for name, entries in deliveries.items():
        for quantity, day in entries:
            _check_number(name, "delivery quantity", quantity)
            _check_number(name, "delivery day", day)
            if day != int(day):
                raise ValueError(f"{name}: delivery day must be a whole number, got {day}")


def _batches(stock: float, shelf: int, entries: list[tuple[float, int]]) -> list[Batch]:
    """Current stock first, then the deliveries by arrival: with one shelf life, that is expiry order."""
    arriving = sorted((int(day), quantity) for quantity, day in entries)
    return [(0, shelf, stock)] + [(day, day + shelf, quantity) for day, quantity in arriving]


def use_batches(batches: list[Batch], amounts: list[float]) -> tuple[list[float], list[float]]:
    """Return (missing quantity per day, quantity never used per batch).

    The batches must be listed in the order they expire; the first usable one is used first.
    """
    left = [quantity for _, _, quantity in batches]
    gaps = []
    for day, need in enumerate(amounts):
        for index, (first, end, _) in enumerate(batches):
            if first <= day < end:
                used = min(left[index], need)
                left[index] -= used
                need -= used
        gaps.append(need)
    return gaps, left


def _spoil_warnings(name: str, unit: str, batches: list[Batch], left: list[float], horizon: int) -> list[str]:
    """Batches that expire inside the horizon with some left. batches[0] is the current stock."""
    warnings = []
    for index, ((first, end, _), unused) in enumerate(zip(batches, left)):
        if end < horizon and unused > 1e-9:
            source = "current stock" if index == 0 else f"the recorded delivery arriving on day {first}"
            warnings.append(f"{name}: {unused:g} {unit} of {source} is left when its shelf life ends "
                            f"and may spoil")
    return warnings


def _order_for_gaps(name: str, gaps: list[float], row: dict,
                    supplier: dict) -> tuple[list[str], dict | None, dict | None]:
    """Split the shortage into (warnings, order line or None, late entry or None)."""
    unit, shelf, lead = row["unit"], row["shelf_life_days"], supplier["lead_time_days"]
    short = [(day, gap) for day, gap in enumerate(gaps) if gap > 1e-9]
    too_late = [(day, gap) for day, gap in short if day < lead]
    orderable = [(day, gap) for day, gap in short if lead <= day < lead + shelf]
    later = [(day, gap) for day, gap in short if day >= lead + shelf]
    warnings: list[str] = []
    line = late = None
    if too_late:
        quantity = sum(gap for _, gap in too_late)
        late = {"ingredient": name, "quantity": quantity, "unit": unit, "first_day": too_late[0][0]}
        warnings.append(f"{name}: short by {quantity:g} {unit} before a delivery can arrive "
                        f"(lead time {lead} days)")
    if later:
        warnings.append(f"{name}: {sum(gap for _, gap in later):g} {unit} needed from day {later[0][0]} "
                        f"is beyond shelf life ({shelf} days) of a delivery now; order again later")
    if orderable:
        total = sum(gap for _, gap in orderable)
        wanted = math.ceil(round(total * 1000, 6)) / 1000  # round() hides float noise
        minimum = supplier["min_order"]
        if wanted < minimum and lead + shelf <= len(gaps):
            warnings.append(f"{name}: minimum order {minimum:g} {unit}, but only {total:g} {unit} of it "
                            f"can be used within its {shelf}-day shelf life; "
                            f"{minimum - total:g} {unit} surplus may spoil")
        line = {"ingredient": name, "quantity": max(wanted, minimum), "unit": unit, "shortfall": wanted,
                "stock": row["stock"], "minimum_applied": wanted < minimum,
                "needed_from": orderable[0][0], "lead_time_days": lead}
    return warnings, line, late


def _plan_ingredient(name: str, daily: list[dict], inventory: dict, suppliers: dict,
                     entries: list[tuple[float, int]]) -> tuple[list[str], dict | None, dict | None]:
    """Return (warnings, order line or None, late entry or None) for one needed ingredient."""
    if name not in inventory:
        return [f"{name}: not in inventory.csv, cannot plan"], None, None
    row = inventory[name]
    _check_stock_row(name, row)
    stock, unit, shelf = row["stock"], row["unit"], row["shelf_life_days"]
    warnings = []
    if stock > 0 and shelf < len(daily):
        warnings.append(f"{name}: age is unknown for current stock; it was counted as received today "
                        f"(shelf life {shelf} days) but may be older, so usable stock may be overestimated")
    if name not in suppliers:
        return warnings + [f"{name}: not in suppliers.csv, cannot order"], None, None
    recipe_units = {day[name][1] for day in daily if name in day}
    if recipe_units != {unit}:
        problem = f"{name}: recipe unit {sorted(recipe_units)} differs from stock unit {unit}"
        return warnings + [problem], None, None
    _check_number(name, "lead_time_days", suppliers[name]["lead_time_days"])
    _check_number(name, "min_order", suppliers[name]["min_order"])
    batches = _batches(stock, shelf, entries)
    gaps, left = use_batches(batches, [day[name][0] if name in day else 0.0 for day in daily])
    warnings += _spoil_warnings(name, unit, batches, left, len(daily))
    more, line, late = _order_for_gaps(name, gaps, row, suppliers[name])
    return warnings + more, line, late


def purchase_plan(prep_by_day: list[dict[str, int]], inventory: dict | None = None,
                  suppliers: dict | None = None, needs=ingredient_needs,
                  deliveries: Deliveries | None = None) -> dict:
    """Return {"orders": {supplier: [line, ...]}, "warnings": [str, ...], "late": [late, ...]}.

    prep_by_day[0] is today. `needs` maps a prep dict to {ingredient: (quantity, unit)}.
    `deliveries` are ordered but not yet in inventory.csv, in the ingredient's stock unit.
    The line and late fields are described in docs/phase3_interfaces.md.
    """
    inventory = load_inventory() if inventory is None else inventory
    suppliers = load_suppliers() if suppliers is None else suppliers
    deliveries = deliveries or {}
    _check_deliveries(deliveries)

    daily = [needs(prep) for prep in prep_by_day]
    names = sorted({name for day in daily for name in day})
    orders: dict[str, list[dict]] = {}
    warnings: list[str] = []
    late: list[dict] = []
    for name in names:
        found, line, missed = _plan_ingredient(name, daily, inventory, suppliers, deliveries.get(name, []))
        warnings += found
        if line:
            orders.setdefault(suppliers[name]["supplier"], []).append(line)
        if missed:
            late.append(missed)
    if any(inventory.get(name, {}).get("stock", 0) > 0 for name in names):
        warnings.insert(0, STOCK_AGE_NOTE)
    return {"orders": orders, "warnings": warnings, "late": late}


def purchase_orders(prep_by_day: list[dict[str, int]], **tables) -> dict[str, list[dict]]:
    """Return {supplier: [{"ingredient": str, "quantity": float, "unit": str, ...}, ...]}."""
    return purchase_plan(prep_by_day, **tables)["orders"]


def stock_status(prep_by_day: list[dict[str, int]], inventory: dict | None = None,
                 needs=ingredient_needs, deliveries: Deliveries | None = None) -> dict[str, str]:
    """green: stock and recorded deliveries cover all days, yellow: day 0, red: cannot cover day 0.

    Batches expire as in use_batches(). Bad stock or delivery values, differing units or a needed
    ingredient without a stock row raise ValueError.
    """
    inventory = load_inventory() if inventory is None else inventory
    deliveries = deliveries or {}
    _check_deliveries(deliveries)
    daily = [needs(p) for p in prep_by_day]
    unknown = sorted({name for day in daily for name in day} - set(inventory))
    if unknown:
        raise ValueError(f"{', '.join(unknown)}: needed but not in inventory.csv")
    status = {}
    for name, info in inventory.items():
        _check_stock_row(name, info)
        recipe_units = {day[name][1] for day in daily if name in day}
        if recipe_units - {info["unit"]}:
            raise ValueError(f"{name}: recipe unit {sorted(recipe_units)} differs from stock unit {info['unit']}")
        amounts = [day[name][0] if name in day else 0.0 for day in daily]
        batches = _batches(info["stock"], info["shelf_life_days"], deliveries.get(name, []))
        gaps, _ = use_batches(batches, amounts)
        if gaps and gaps[0] > 1e-9:
            status[name] = "red"
        elif any(gap > 1e-9 for gap in gaps):
            status[name] = "yellow"
        else:
            status[name] = "green"
    return status
