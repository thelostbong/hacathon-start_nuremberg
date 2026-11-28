"""Phase 3 (Member 3): drinks per guest x menu share, same method as src/prep.py."""
import math

from src.data_loader import load_history, load_master


def historical_drinks_per_guest() -> float:
    """Taken from the synthetic history."""
    history = load_history()
    return float(history["drinks_sold"].sum() / history["total_guests"].sum())


def drink_list(guests: int, drinks_per_guest: float | None = None) -> dict[str, int]:
    """Return {drink name: quantity}. The total is rounded up and split by largest remainder."""
    if guests < 0:
        raise ValueError(f"guests must not be negative, got {guests}")
    if drinks_per_guest is None:
        drinks_per_guest = historical_drinks_per_guest()
    menu = load_master("menu")
    drinks = menu[menu["category"] == "drink"]
    total = math.ceil(round(guests * drinks_per_guest, 6))
    exact = {item: total * share for item, share in zip(drinks["item"], drinks["share_of_orders"])}
    counts = {item: int(value) for item, value in exact.items()}
    by_remainder = sorted(exact, key=lambda item: exact[item] - counts[item], reverse=True)
    for item in by_remainder[: total - sum(counts.values())]:
        counts[item] += 1
    return counts
