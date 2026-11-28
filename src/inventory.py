"""Phase 3 (Member 3): 7-day needs vs stock (plan section 3.3).

Pass prep built from the UPPER forecast (high) so the order carries safety stock. A prep dict may
hold pizzas and drinks together: ingredient_needs() reads every item that has a recipe.

Stock is used up day by day. A missing quantity is ordered only if it falls after the delivery
(today + lead time) and within the ingredient's shelf life. A gap before delivery is a warning,
because no order can arrive in time. Orders below the supplier minimum are raised to it.
"""
import math

from src.data_loader import load_master
from src.prep import ingredient_needs


def load_inventory() -> dict[str, dict]:
    table = load_master("inventory")
    return {r.ingredient: {"stock": float(r.current_stock), "unit": r.unit,
                           "shelf_life_days": int(r.shelf_life_days)} for r in table.itertuples()}


def load_suppliers() -> dict[str, dict]:
    table = load_master("suppliers")
    return {r.ingredient: {"supplier": r.supplier, "lead_time_days": int(r.lead_time_days),
                           "min_order": float(r.min_order), "email": r.email} for r in table.itertuples()}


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
        if name not in suppliers:
            warnings.append(f"{name}: not in suppliers.csv, cannot order")
            continue
        unit = inventory[name]["unit"]
        recipe_units = {day[name][1] for day in daily if name in day}
        if recipe_units != {unit}:
            warnings.append(f"{name}: recipe unit {sorted(recipe_units)} differs from stock unit {unit}")
            continue
        stock = inventory[name]["stock"]
        shelf = inventory[name]["shelf_life_days"]
        lead = suppliers[name]["lead_time_days"]
        too_late = orderable = later = window_need = 0.0
        first_later = None
        for index, day in enumerate(daily):
            need = day[name][0] if name in day else 0.0
            if lead <= index < lead + shelf:
                window_need += need
            used = min(stock, need)
            stock -= used
            gap = need - used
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
            if wanted < minimum and lead + shelf <= len(daily) and minimum > window_need + 1e-9:
                warnings.append(f"{name}: minimum order {minimum:g} {unit} exceeds the {window_need:g} {unit} "
                                f"usable within its {shelf}-day shelf life; the surplus may spoil")
            orders.setdefault(suppliers[name]["supplier"], []).append({
                "ingredient": name, "quantity": max(wanted, minimum), "unit": unit,
                "shortfall": wanted, "stock": inventory[name]["stock"], "minimum_applied": wanted < minimum})
    return {"orders": orders, "warnings": warnings}


def purchase_orders(prep_by_day: list[dict[str, int]], **tables) -> dict[str, list[dict]]:
    """Return {supplier: [{"ingredient": str, "quantity": float, "unit": str, ...}, ...]}."""
    return purchase_plan(prep_by_day, **tables)["orders"]


def stock_status(prep_by_day: list[dict[str, int]], inventory: dict | None = None,
                 needs=ingredient_needs) -> dict[str, str]:
    """green: stock covers all days, yellow: covers day 0 only, red: cannot cover day 0."""
    inventory = load_inventory() if inventory is None else inventory
    daily = [needs(p) for p in prep_by_day]
    status = {}
    for name, info in inventory.items():
        amounts = [day[name][0] if name in day else 0.0 for day in daily]
        if info["stock"] < (amounts[0] if amounts else 0):
            status[name] = "red"
        elif info["stock"] < sum(amounts):
            status[name] = "yellow"
        else:
            status[name] = "green"
    return status
