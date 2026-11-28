"""Phase 1 (Member 1): synthetic history. Patterns to build in: plan section 3, Phase 1."""
from datetime import date


def generate(start: date, end: date, seed: int = 0) -> tuple[list[dict], list[dict]]:
    """Return (daily_history rows, booking_curve rows) with the columns in data/generated/."""
    raise NotImplementedError("data generator")
