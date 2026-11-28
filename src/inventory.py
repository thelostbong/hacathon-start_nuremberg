"""Phase 3 (Member 3): 7-day needs vs stock (plan section 3.3).

Use the upper forecast for safety stock; respect lead time, shelf life and minimum order.
"""


def purchase_orders(prep_by_day: list[dict[str, int]]) -> dict[str, list[dict]]:
    """Return {supplier: [{"ingredient": str, "quantity": float, "unit": str}, ...]}."""
    raise NotImplementedError("ordering logic")
