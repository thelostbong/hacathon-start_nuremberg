"""Phase 3 (Member 3): guests x pizzas per guest x menu share (plan section 3.2).

Started in Phase 2 with dummy forecast numbers. Try it with: python -m src.prep
"""
import math

from src.data_loader import load_history, load_master

# The plan's example of a forecast. These are not predictions.
DUMMY_FORECAST = {"guests": 95, "low": 85, "high": 110}


def historical_pizzas_per_guest() -> float:
    """Taken from the synthetic history."""
    history = load_history()
    return float(history["pizzas_sold"].sum() / history["total_guests"].sum())


def prep_list(guests: int, pizzas_per_guest: float | None = None) -> dict[str, int]:
    """Return {menu item: quantity to prepare}. Pizzas only; the total is rounded up."""
    if guests < 0:
        raise ValueError(f"guests must not be negative, got {guests}")
    if pizzas_per_guest is None:
        pizzas_per_guest = historical_pizzas_per_guest()
    menu = load_master("menu")
    pizzas = menu[menu["category"] == "pizza"]
    total = math.ceil(round(guests * pizzas_per_guest, 6))  # round() hides float noise
    exact = {item: total * share for item, share in zip(pizzas["item"], pizzas["share_of_orders"])}
    counts = {item: int(value) for item, value in exact.items()}
    # Give the pizzas lost by rounding down to the largest remainders, so the counts add up.
    by_remainder = sorted(exact, key=lambda item: exact[item] - counts[item], reverse=True)
    for item in by_remainder[: total - sum(counts.values())]:
        counts[item] += 1
    return counts


def ingredient_needs(prep: dict[str, int]) -> dict[str, tuple[float, str]]:
    """Return {ingredient: (quantity, unit)} for a prep list. One dough ball per pizza."""
    recipes = load_master("recipes")
    unknown = sorted(set(prep) - set(recipes["item"]))
    if unknown:
        raise ValueError(f"No recipe for: {', '.join(unknown)}")
    # A blank quantity loads as nan, and sum() would silently leave the ingredient out.
    bad = recipes[~(recipes["quantity"] >= 0) | (recipes["quantity"] == math.inf)]
    if not bad.empty:
        rows = ", ".join(f"{item} / {ingredient}" for item, ingredient in zip(bad["item"], bad["ingredient"]))
        raise ValueError(f"recipes.csv needs a quantity of 0 or more for: {rows}")
    needed = recipes.assign(total=recipes["quantity"] * recipes["item"].map(prep).fillna(0))
    totals = needed.groupby(["ingredient", "unit"])["total"].sum()
    return {name: (float(total), unit) for (name, unit), total in totals.items() if total > 0}


if __name__ == "__main__":
    print("Dummy forecast and synthetic demo data, not real numbers.")
    for label, guests in DUMMY_FORECAST.items():
        pizzas = prep_list(guests)
        print(f"{label}: {guests} guests -> {sum(pizzas.values())} dough balls")
    expected = prep_list(DUMMY_FORECAST["guests"])
    print(expected)
    for name, (quantity, unit) in ingredient_needs(expected).items():
        print(f"  {name}: {quantity:g} {unit}")
