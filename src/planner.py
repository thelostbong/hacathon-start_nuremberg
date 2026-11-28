"""Phase 3: connect the forecast to prep, staffing, stock status, orders and email drafts.

Prep and staffing use the expected forecast, and also show a busy day (upper forecast).
Orders and stock status use the upper forecast, which is the safety stock (plan section 3.3).
"""
import re
from collections.abc import Callable
from datetime import date, timedelta

import numpy as np

from src.data_loader import load_booking_curve
from src.drinks import drink_list
from src.email_draft import draft_email
from src.inventory import load_suppliers, purchase_plan, stock_status
from src.model import forecast_warnings, predict
from src.pending import to_deliveries
from src.prep import ingredient_needs, prep_list
from src.shifts import Assumptions, load_assumptions, plan_day_staff
from src.staffing import describe
from src.weather import get_weather

WEEK_DAYS = 7
STATUS_LABELS = {
    "red": "🔴 Red: cannot cover today",
    "yellow": "🟡 Yellow: covers today, not the whole week",
    "green": "🟢 Green: covers the whole week",
}
STATUS_ORDER = {"red": 0, "yellow": 1, "green": 2}


def week_dates(today: date) -> list[date]:
    return [today + timedelta(offset) for offset in range(WEEK_DAYS)]


def typical_bookings(today: date) -> dict[date, int]:
    """Example numbers for the form: the median booked guests in the synthetic history."""
    median = load_booking_curve().groupby("days_ahead")["guests_so_far"].median()
    return {
        day: int(round(float(np.interp(offset, median.index, median.to_numpy()))))
        for offset, day in enumerate(week_dates(today))
    }


def _demand(guests: int, assumptions: Assumptions) -> dict:
    pizzas, drinks = prep_list(guests), drink_list(guests)
    staff = plan_day_staff(guests, sum(pizzas.values()), sum(drinks.values()), assumptions)
    return {"guests": guests, "pizzas": pizzas, "drinks": drinks, "staff": staff}


def _plan_day(day: date, offset: int, booked: int, event: bool, assumptions: Assumptions,
              forecast: Callable, weather: Callable, warn: Callable) -> dict:
    conditions = weather(day)
    numbers = forecast(day, booked, event, days_ahead=offset, weather=conditions)
    expected = _demand(numbers["guests"], assumptions)
    return {
        "date": day, "booked": booked, "event": event, "weather": conditions, "forecast": numbers,
        "warnings": warn(day, booked, offset),
        "expected": expected,
        "busy": _demand(numbers["high"], assumptions),
        "ingredients": ingredient_needs(expected["pizzas"]),  # kitchen prep: pizzas only
    }


def _with_dates(warnings: list[str], today: date) -> list[str]:
    """The ordering code counts days from 0, so 'day 4' is the fifth day. Show the date."""
    def dated(match: re.Match) -> str:
        day = today + timedelta(int(match[2]))
        return f"{match[1]} {day:%a %d %b}"

    return [re.sub(r"\b(from|on) day (\d+)", dated, text) for text in warnings]


def _email_drafts(orders: dict[str, list[dict]], suppliers: dict, today: date) -> dict[str, str]:
    return {
        supplier: draft_email(supplier, lines, to=suppliers[lines[0]["ingredient"]]["email"], today=today)
        for supplier, lines in orders.items()
    }


def plan_week(today: date, bookings: dict[date, int], events: set[date], pending: list[dict],
              forecast: Callable = predict, weather: Callable = get_weather,
              warn: Callable = forecast_warnings, inventory: dict | None = None) -> dict:
    """Plan the 7 days from today. bookings holds the guests booked so far for each of them."""
    missing = [day.isoformat() for day in week_dates(today) if day not in bookings]
    if missing:
        raise ValueError(f"No booked guests for: {', '.join(missing)}")
    assumptions = load_assumptions()
    days = [
        _plan_day(day, offset, bookings[day], day in events, assumptions, forecast, weather, warn)
        for offset, day in enumerate(week_dates(today))
    ]
    safety = [{**day["busy"]["pizzas"], **day["busy"]["drinks"]} for day in days]
    deliveries, pending_warnings = to_deliveries(pending, today)
    suppliers = load_suppliers()
    purchase = purchase_plan(safety, inventory=inventory, suppliers=suppliers, deliveries=deliveries)
    return {
        "today": today, "days": days, "assumptions": assumptions,
        "orders": purchase["orders"], "late": purchase["late"],
        "warnings": pending_warnings + _with_dates(purchase["warnings"], today),
        "status": stock_status(safety, inventory=inventory, deliveries=deliveries),
        "emails": _email_drafts(purchase["orders"], suppliers, today),
    }


def stock_table(plan: dict) -> list[dict[str, str]]:
    """Rows for the inventory view. A shortage before delivery is shown whatever the colour."""
    late = {item["ingredient"]: item for item in plan["late"]}

    def alert(name: str) -> str:
        if name not in late:
            return ""
        item = late[name]
        first = plan["today"] + timedelta(item["first_day"])
        return f"⚠️ short {item['quantity']:g} {item['unit']} from {first:%a %d %b}"

    ordered = sorted(plan["status"], key=lambda n: (n not in late, STATUS_ORDER[plan["status"][n]], n))
    return [
        {"Ingredient": name, "Status": STATUS_LABELS[plan["status"][name]],
         "Shortage before delivery": alert(name)}
        for name in ordered
    ]


def prep_summary(day: dict) -> str:
    """For example: 'Make 60 dough balls, prep 5.0 kg mozzarella'."""
    dough_balls = sum(day["expected"]["pizzas"].values())
    mozzarella_g = day["ingredients"].get("mozzarella", (0.0, "g"))[0]
    return f"Make {dough_balls} dough balls, prep {mozzarella_g / 1000:.1f} kg mozzarella"


def staff_lines(day: dict, level: str = "expected") -> list[str]:
    """For example: 'Saturday dinner: 4 service, 3 kitchen, 1 bar'."""
    return [
        describe(f"{day['date']:%A} {shift.lower()}", staff)
        for shift, staff in day[level]["staff"].items()
    ]
