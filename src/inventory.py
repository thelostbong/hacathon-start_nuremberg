"""Phase 3 (Member 3): 7-day needs vs stock (plan section 3.3).

Pass prep built from the UPPER forecast (high) so the order carries safety stock. A prep dict may
hold pizzas and drinks together: ingredient_needs() reads every item that has a recipe.

Stock is used up day by day. A missing quantity is ordered only if it falls after the delivery
(today + lead time) and within the ingredient's shelf life. A gap before delivery is a warning,
because no order can arrive in time. Orders below the supplier minimum are raised to it.

Temporary rule for existing stock: its arrival date is unknown, so its shelf life counts from
today and it can only be used on day indexes < shelf_life_days (0 means never). It may already
be older than that, so usable stock may be overestimated.
"""
import math

import pandas as pd

from src.data_loader import load_master
from src.prep import ingredient_needs

STOCK_AGE_NOTE = ("Stock arrival dates are unknown. All current stock was counted as received today, so any "
                  "of it may be older than counted and expire sooner.")


def _load_unique(name: str) -> pd.DataFrame:
    table = load_master(name)
    repeated = sorted(set(table.loc[table["ingredient"].duplicated(), "ingredient"]))
    if repeated:  # a dict would silently keep only the last row
        raise ValueError(f"{name}.csv lists {', '.join(repeated)} more than once")
    return table


def load_inventory() -> dict[str, dict]:
    table = _load_unique("inventory")
    return {r.ingredient: {"stock": float(r.current_stock), "unit": r.unit,
                           "shelf_life_days": int(r.shelf_life_days)} for r in table.itertuples()}


def load_suppliers() -> dict[str, dict]:
    table = _load_unique("suppliers")
    return {r.ingredient: {"supplier": r.supplier, "lead_time_days": int(r.lead_time_days),
                           "min_order": float(r.min_order), "email": r.email} for r in table.itertuples()}


def _check_number(name: str, field: str, value: float) -> None:
    """A blank cell loads as nan, which would silently hide a shortage or a supplier minimum."""
    if not (math.isfinite(value) and value >= 0):
        raise ValueError(f"{name}: {field} must be a number of 0 or more, got {value}")


def _check_stock_row(name: str, row: dict) -> None:
    _check_number(name, "current_stock", row["stock"])
    _check_number(name, "shelf_life_days", row["shelf_life_days"])


def stock_gaps(stock: float, shelf_life_days: int, amounts: list[float]) -> tuple[list[float], float]:
    """Use existing stock day by day. Return (missing quantity per day, stock never used)."""
    gaps = []
    for index, need in enumerate(amounts):
        used = min(stock, need) if index < shelf_life_days else 0.0
        stock -= used
        gaps.append(need - used)
    return gaps, stock


def purchase_plan(prep_by_day: list[dict[str, int]], inventory: dict | None = None,
                  suppliers: dict | None = None, needs=ingredient_needs) -> dict:
    """Return {"orders": {supplier: [line, ...]}, "warnings": [str, ...]}.

    A line is {"ingredient", "quantity", "unit", "shortfall", "stock", "minimum_applied"}.
    prep_by_day[0] is today. `needs` maps a prep dict to {ingredient: (quantity, unit)}.
    """
    inventory = load_inventory() if inventory is None else inventory
    suppliers = load_suppliers() if suppliers is None else suppliers

    daily = [needs(prep) for prep in prep_by_day]
    orders: dict[str, list[dict]] = {}
    warnings: list[str] = []

    for name in sorted({name for day in daily for name in day}):
        if name not in inventory:
            warnings.append(f"{name}: not in inventory.csv, cannot plan")
            continue
        _check_stock_row(name, inventory[name])
        stock = inventory[name]["stock"]
        shelf = inventory[name]["shelf_life_days"]
        expires_in_horizon = stock > 0 and shelf < len(daily)
        if expires_in_horizon:
            warnings.append(f"{name}: age is unknown for current stock; it was counted as received today "
                            f"(shelf life {shelf} days) but may be older, so usable stock may be overestimated")
        if name not in suppliers:
            warnings.append(f"{name}: not in suppliers.csv, cannot order")
            continue
        unit = inventory[name]["unit"]
        recipe_units = {day[name][1] for day in daily if name in day}
        if recipe_units != {unit}:
            warnings.append(f"{name}: recipe unit {sorted(recipe_units)} differs from stock unit {unit}")
            continue
        lead = suppliers[name]["lead_time_days"]
        _check_number(name, "lead_time_days", lead)
        _check_number(name, "min_order", suppliers[name]["min_order"])
        amounts = [day[name][0] if name in day else 0.0 for day in daily]
        gaps, unused = stock_gaps(stock, shelf, amounts)
        if expires_in_horizon and unused > 1e-9:
            warnings.append(f"{name}: {unused:g} {unit} of current stock is left when its shelf life ends "
                            f"and may spoil")
        too_late = orderable = later = 0.0
        first_later = None
        for index, gap in enumerate(gaps):
            if gap <= 1e-9:
                continue
            if index < lead:
                too_late += gap
            elif index < lead + shelf:
                orderable += gap
            else:
                later += gap
                first_later = index if first_later is None else first_later
        if too_late > 1e-9:
            warnings.append(f"{name}: short by {too_late:g} {unit} before a delivery can arrive "
                            f"(lead time {lead} days)")
        if later > 1e-9:
            warnings.append(f"{name}: {later:g} {unit} needed from day {first_later} is beyond shelf life "
                            f"({shelf} days) of a delivery now; order again later")
        if orderable > 1e-9:
            wanted = math.ceil(orderable * 1000) / 1000
            minimum = suppliers[name]["min_order"]
            if wanted < minimum and lead + shelf <= len(daily):
                warnings.append(f"{name}: minimum order {minimum:g} {unit}, but only {orderable:g} {unit} of it "
                                f"can be used within its {shelf}-day shelf life; "
                                f"{minimum - orderable:g} {unit} surplus may spoil")
            orders.setdefault(suppliers[name]["supplier"], []).append({
                "ingredient": name, "quantity": max(wanted, minimum), "unit": unit,
                "shortfall": wanted, "stock": inventory[name]["stock"], "minimum_applied": wanted < minimum})
    if any(inventory.get(name, {}).get("stock", 0) > 0 for day in daily for name in day):
        warnings.insert(0, STOCK_AGE_NOTE)
    return {"orders": orders, "warnings": warnings}


def purchase_orders(prep_by_day: list[dict[str, int]], **tables) -> dict[str, list[dict]]:
    """Return {supplier: [{"ingredient": str, "quantity": float, "unit": str, ...}, ...]}."""
    return purchase_plan(prep_by_day, **tables)["orders"]


def stock_status(prep_by_day: list[dict[str, int]], inventory: dict | None = None,
                 needs=ingredient_needs) -> dict[str, str]:
    """green: usable stock covers all days, yellow: covers day 0, red: cannot cover day 0.

    Stock expires as in stock_gaps(). Bad stock values, differing units or a needed ingredient
    without a stock row raise ValueError.
    """
    inventory = load_inventory() if inventory is None else inventory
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
        gaps, _ = stock_gaps(info["stock"], info["shelf_life_days"], amounts)
        if gaps and gaps[0] > 1e-9:
            status[name] = "red"
        elif any(gap > 1e-9 for gap in gaps):
            status[name] = "yellow"
        else:
            status[name] = "green"
    return status
