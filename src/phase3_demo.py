"""Phase 3 end-to-end check on the SYNTHETIC dataset: python -m src.phase3_demo

Replays the last 7 days of history as if planned 7 days earlier: forecast -> staffing, prep,
ingredient needs, purchase orders. Then compares the plan with what the history says happened
and prints anomalies. All restaurant data is synthetic.

DEMO ASSUMPTIONS (not business rules, not saved to data/master/rules.csv): the staffing
ratios are the two ends of the ranges in the plan, section 3.1. The plan gives no figure for the
bar or for the share of pizzas made in the peak hour, so those two are placeholders.
"""
from datetime import timedelta

from src.data_loader import load_booking_curve, load_history, load_master
from src.drinks import drink_list, historical_drinks_per_guest
from src.inventory import load_inventory, load_suppliers, purchase_plan, stock_status
from src.model import predict
from src.prep import historical_pizzas_per_guest, ingredient_needs, prep_list
from src.staffing import plan_staff

DEMO_RULES = {
    "tight": {"guests_per_server": 20, "pizzas_per_cook_hour": 30, "drinks_per_bar_staff": 150},
    "loose": {"guests_per_server": 25, "pizzas_per_cook_hour": 40, "drinks_per_bar_staff": 150},
}
PEAK_HOUR_SHARE = 0.25  # placeholder: share of a day's pizzas made in the busiest hour
PLAN_AHEAD = 7


def main() -> None:
    history = load_history().set_index("date")
    curve = load_booking_curve().set_index(["date", "days_ahead"])
    days = list(history.index[-7:])
    inventory, suppliers = load_inventory(), load_suppliers()
    anomalies: list[str] = []

    print("SYNTHETIC DATA. Staffing ratios are demo assumptions from the plan's ranges.\n")
    print(f"pizzas per guest {historical_pizzas_per_guest():.3f}, drinks per guest "
          f"{historical_drinks_per_guest():.3f} (from history)\n")

    header = f"{'date':10} {'day':3} {'booked@7':>8} {'forecast':>14} {'actual':>6} {'pizzas(high)':>12} {'sold':>5}  staff tight / loose (svc,kit,bar)"
    print(header)
    prep_high, prep_mid = [], []
    for day in days:
        row = history.loc[day]
        booked = int(curve.loc[(day, PLAN_AHEAD), "guests_so_far"])
        f = predict(day.date(), booked, bool(row["local_event"]), days_ahead=PLAN_AHEAD)
        pizzas_high = prep_list(f["high"])
        drinks_high = drink_list(f["high"])
        prep_high.append({**pizzas_high, **drinks_high})
        prep_mid.append({**prep_list(f["guests"]), **drink_list(f["guests"])})
        total_pizzas = sum(pizzas_high.values())
        peak = round(total_pizzas * PEAK_HOUR_SHARE)
        staff = {k: plan_staff(f["high"], peak, sum(drinks_high.values()), r) for k, r in DEMO_RULES.items()}
        fmt = lambda s: f"{s['service']},{s['kitchen']},{s['bar']}"
        print(f"{day.date()} {row['weekday']:3} {booked:8} {f['low']:>4}-{f['guests']:>3}-{f['high']:>3} "
              f"{int(row['total_guests']):6} {total_pizzas:12} {int(row['pizzas_sold']):5}  "
              f"{fmt(staff['tight'])} / {fmt(staff['loose'])}")
        if not f["low"] <= row["total_guests"] <= f["high"]:
            anomalies.append(f"{day.date()}: actual guests {int(row['total_guests'])} outside forecast range "
                             f"{f['low']}-{f['high']}")
        if row["pizzas_sold"] > total_pizzas:
            anomalies.append(f"{day.date()}: sold {int(row['pizzas_sold'])} pizzas but prep from the upper forecast "
                             f"was {total_pizzas}")
        if staff["tight"]["service"] > 8:
            anomalies.append(f"{day.date()}: {staff['tight']['service']} servers for {f['high']} guests. The ratio is per "
                             f"shift but the forecast is for the whole day (lunch + dinner); needs a shift split rule")

    print("\nPrep for the day with the most guests (upper forecast):")
    busiest = max(range(7), key=lambda i: sum(prep_high[i].values()))
    print({k: v for k, v in prep_high[busiest].items()})

    plan = purchase_plan(prep_high, inventory, suppliers)
    print("\nPURCHASE ORDERS (7 days, upper forecast, today's stock from data/master/inventory.csv)")
    if not plan["orders"]:
        print("  none")
    for supplier, lines in plan["orders"].items():
        print(f"  {supplier}")
        for l in lines:
            note = " (raised to supplier minimum)" if l["minimum_applied"] else ""
            print(f"    {l['ingredient']:16} order {l['quantity']:>9g} {l['unit']:3} short by {l['shortfall']:g} after stock of {l['stock']:g}{note}")
    print("\nWARNINGS")
    for w in plan["warnings"] or ["none"]:
        print("  " + w)

    status = stock_status(prep_high, inventory)
    print("\nSTOCK STATUS", {c: [n for n, s in status.items() if s == c] for c in ("red", "yellow", "green")})

    # --- anomaly checks on the plan and on the master data ---
    for w in plan["warnings"]:
        anomalies.append("order plan: " + w)
    mid_need = [ingredient_needs(p) for p in prep_mid]
    week_need = {}
    for day in mid_need:
        for name, (q, unit) in day.items():
            week_need[name] = week_need.get(name, 0.0) + q
    for name, info in inventory.items():
        weekly = week_need.get(name, 0.0)
        sup = suppliers.get(name)
        if sup is None:
            anomalies.append(f"{name}: in stock but has no supplier row")
            continue
        if weekly == 0:
            anomalies.append(f"{name}: in stock but no recipe uses it")
            continue
        per_day = weekly / 7
        days_of_stock = info["stock"] / per_day
        if days_of_stock < sup["lead_time_days"]:
            anomalies.append(f"{name}: stock lasts {days_of_stock:.1f} days, shorter than lead time {sup['lead_time_days']}")
        if days_of_stock > info["shelf_life_days"]:
            anomalies.append(f"{name}: stock lasts {days_of_stock:.0f} days but shelf life is {info['shelf_life_days']} (waste)")
        if sup["min_order"] / per_day > info["shelf_life_days"]:
            anomalies.append(f"{name}: minimum order {sup['min_order']:g} {info['unit']} is {sup['min_order']/per_day:.0f} "
                             f"days of use, shelf life only {info['shelf_life_days']} (forced waste)")
    menu = load_master("menu")
    for cat in ("pizza", "drink"):
        total = menu.loc[menu.category == cat, "share_of_orders"].sum()
        if abs(total - 1) > 0.001:
            anomalies.append(f"menu {cat} shares sum to {total}")
    recipes = load_master("recipes")
    for item in menu["item"]:
        if item not in set(recipes["item"]):
            anomalies.append(f"menu item {item} has no recipe")

    print(f"\nANOMALIES ({len(anomalies)})")
    for a in anomalies or ["none"]:
        print("  - " + a)


if __name__ == "__main__":
    main()
