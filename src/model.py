"""Phase 2 (Member 2): guest forecast. Beat the baseline; use a time-based split; report MAE."""
from datetime import date


def predict(day: date, reserved_guests: int, local_event: bool = False) -> dict[str, int]:
    """Return {"guests": int, "low": int, "high": int}. This is the team's shared contract."""
    raise NotImplementedError("guest forecast")


def forecast_week(start: date, reserved_by_day: dict[date, int]) -> dict[date, dict[str, int]]:
    """Return predict()-shaped results for the 7 days from start."""
    raise NotImplementedError("7-day forecast")
