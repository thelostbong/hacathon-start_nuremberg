"""Phase 4 (Member 4): supplier email draft. Never sends; the manager approves first."""
from datetime import date, timedelta


def draft_email(supplier: str, lines: list[dict], to: str = "", today: date | None = None) -> str:
    """Return the plain-text draft for one purchase order.

    Each line needs "ingredient", "quantity", "unit" and "needed_from" (day index from today of
    the first day the ordered goods are needed).
    """
    if not lines:
        raise ValueError(f"no order lines for {supplier}, nothing to draft")
    if any("\n" in text or "\r" in text for text in (supplier, to)):
        raise ValueError("supplier and recipient must each be a single line")
    today = date.today() if today is None else today
    return "\n".join([
        "DRAFT - not sent",
        f"To: {to}",
        f"Subject: Order request for {supplier}",
        "",
        "Hello,",
        "",
        "We would like to order:",
        "",
        *(_order_line(line, today) for line in lines),
        "",
        "Please confirm the delivery date for each item, and tell us if any of them "
        "cannot arrive by the date it is needed from.",
        "",
        "Thank you",
    ]) + "\n"


def _order_line(line: dict, today: date) -> str:
    quantity = f"{line['quantity']:.3f}".rstrip("0").rstrip(".")  # order quantities have 3 decimals
    needed = today + timedelta(days=line["needed_from"])
    return f"- {line['ingredient']}: {quantity} {line['unit']}, needed from {needed.isoformat()}"
