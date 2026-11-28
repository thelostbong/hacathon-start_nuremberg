"""The planner tools the voice agent may call. Every number the agent says comes from here.

The forecast is src.model.predict, the prep list src.prep. Staffing and ordering wait for
Phase 3 (src/staffing.py, src/inventory.py, src/email_draft.py): until those exist, the
matching tools raise Unavailable and the agent says so instead of guessing.
"""
from dataclasses import dataclass
from datetime import date, datetime
from functools import cached_property
from pathlib import Path

import holidays
import pandas as pd

from src import config, email_draft, inventory, prep
from src.data_loader import load_history, load_master
from src.model import forecast_warnings, predict
from src.voice.feedback import Feedback
from src.weather import get_weather

OUTBOX_DIR = config.DATA_DIR / "outbox"
# Weather counts as extreme outside these shares of the observed history.
EXTREME_WEATHER_QUANTILES = (0.05, 0.95)


class Unavailable(Exception):
    """The tool needs Phase 3 rules that the team has not agreed yet."""


@dataclass
class Forecast:
    day: date
    booked: int
    guests: int
    low: int
    high: int
    reasons: list[str]  # why the forecast is uncertain; codes the speech templates know


class PlannerTools:
    def __init__(self, feedback: Feedback | None = None, outbox: Path = OUTBOX_DIR):
        self.feedback = feedback or Feedback()
        self.outbox = Path(outbox)

    # Forecast

    @cached_property
    def _weather_limits(self) -> dict[str, float]:
        weather = pd.read_csv(config.RAW_DIR / "weather.csv")
        low, high = EXTREME_WEATHER_QUANTILES
        return {
            "cold": float(weather["temp_c"].quantile(low)),
            "hot": float(weather["temp_c"].quantile(high)),
            "rain": float(weather["rain_mm"].quantile(high)),
        }

    @cached_property
    def guests_per_booking(self) -> float:
        """Average party size in the guest history."""
        history = load_history()
        return float(history["reserved_guests"].sum() / history["reservations_count"].sum())

    def forecast(self, day: date, booked: int, today: date, local_event: bool = False) -> Forecast:
        """Raises ValueError for days the model cannot forecast or impossible bookings."""
        days_ahead = (day - today).days
        weather = get_weather(day, today)
        result = predict(day, booked, local_event, days_ahead=days_ahead, weather=weather)
        reasons = []
        if day in holidays.country_holidays("DE", subdiv=config.STATE, years=day.year):
            reasons.append("holiday")
        if local_event:
            reasons.append("event")
        limits = self._weather_limits
        if weather["temp_c"] >= limits["hot"]:
            reasons.append("hot")
        if weather["temp_c"] <= limits["cold"]:
            reasons.append("cold")
        if weather["rain_mm"] >= limits["rain"]:
            reasons.append("rain")
        for warning in forecast_warnings(day, booked, days_ahead):
            reasons.append("many_bookings" if "booked is more than" in warning else "old_history")
        return Forecast(day, booked, result["guests"], result["low"], result["high"], reasons)

    # Prep and stock

    def prep_list(self, guests: int) -> dict[str, int]:
        return prep.prep_list(guests)

    def ingredient_needs(self, guests: int) -> dict[str, tuple[float, str]]:
        return prep.ingredient_needs(prep.prep_list(guests))

    def stock(self) -> dict[str, tuple[float, str]]:
        return self.feedback.stock()

    def check_stock(self, forecasts: list[Forecast]) -> dict[str, list[dict]]:
        """Pizza ingredients needed over these days against current stock.

        'short': not enough even for the expected guests. 'tight': enough for the expected
        guests, not for the upper end of the range (the plan's safety stock).
        """
        expected: dict[str, float] = {}
        upper: dict[str, float] = {}
        for forecast in forecasts:
            for name, (quantity, _) in self.ingredient_needs(forecast.guests).items():
                expected[name] = expected.get(name, 0.0) + quantity
            for name, (quantity, _) in self.ingredient_needs(forecast.high).items():
                upper[name] = upper.get(name, 0.0) + quantity
        stock = self.stock()
        result = {"short": [], "tight": []}
        for name, need_high in upper.items():
            have, unit = stock.get(name, (0.0, ""))
            need = expected.get(name, 0.0)
            line = {"ingredient": name, "need": need, "need_high": need_high, "stock": have, "unit": unit}
            if have < need:
                result["short"].append(line)
            elif have < need_high:
                result["tight"].append(line)
        for lines in result.values():
            lines.sort(key=lambda line: line["stock"] / line["need_high"] if line["need_high"] else 1)
        return result

    # Phase 3: staffing and ordering

    def staffing_available(self) -> bool:
        """False until Phase 3 agrees the staffing ratios and the lunch / dinner split."""
        return False

    def staff_plan(self, forecast: Forecast, shift: str) -> dict[str, int]:
        """{"service", "kitchen", "bar"} for one shift. The shift split is not agreed yet."""
        raise Unavailable("staffing")

    def ordering_available(self) -> bool:
        """True once Phase 3 has written both the ordering logic and the email draft."""
        for probe in (lambda: inventory.purchase_orders([]), lambda: email_draft.draft_email("", [])):
            try:
                probe()
            except NotImplementedError:
                return False
            except Exception:  # written, but an empty probe is not a valid order
                pass
        return True

    def draft_orders(self, prep_by_day: list[dict[str, int]]) -> dict[str, list[dict]]:
        try:
            return inventory.purchase_orders(prep_by_day)
        except NotImplementedError as error:
            raise Unavailable("ordering") from error

    def supplier(self, name: str) -> dict:
        """Email and the longest lead time of a supplier, from data/master/suppliers.csv."""
        suppliers = load_master("suppliers")
        rows = suppliers[suppliers["supplier"] == name]
        if rows.empty:
            raise ValueError(f"Unknown supplier: {name}")
        return {"email": rows["email"].iloc[0], "lead_time_days": int(rows["lead_time_days"].max())}

    def draft_email(self, supplier: str, lines: list[dict]) -> str:
        try:
            return email_draft.draft_email(supplier, lines)
        except NotImplementedError as error:
            raise Unavailable("ordering") from error

    def save_approved(self, supplier: str, email: str, body: str, approval: str) -> Path:
        """Write the approved order to the outbox. It does not leave this machine."""
        self.outbox.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now()
        safe = "".join(char if char.isalnum() else "_" for char in supplier).strip("_")
        path = self.outbox / f"{stamp:%Y%m%d-%H%M%S}_{safe}.eml"
        path.write_text(
            f"To: {email}\nSubject: Order from {config.CITY} pizzeria\n"
            f"X-Approved: {stamp.isoformat(timespec='seconds')} by voice: {approval}\n\n{body}\n",
            encoding="utf-8",
        )
        return path

    # Deliveries and actuals

    def record_delivery(self, ingredient: str, quantity: float, unit: str, day: date) -> float:
        """Add a delivery. Returns the new stock in the stock unit."""
        self.feedback.change_stock(ingredient, quantity, unit, "delivery", day)
        return self.stock()[ingredient][0]

    def record_actuals(self, day: date, guests: int | None, used: list[tuple[str, float, str]]) -> None:
        self.feedback.record_actuals(day, guests, used)
