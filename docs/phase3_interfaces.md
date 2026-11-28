# Phase 3 interfaces

How the Phase 3 parts fit together. All restaurant data is synthetic or made-up demo data.

## Ordering (`src/inventory.py`)

Day indexes count from today (0 = today). A *batch* is stock usable from one day until its shelf
life ends. Current stock is a batch from day 0 (arrival date unknown, temporary rule). A recorded
delivery arriving on day `a` is usable on days `a .. a + shelf_life_days - 1`. Batches that expire
first are used first.

```python
purchase_plan(prep_by_day, inventory=None, suppliers=None, needs=ingredient_needs, deliveries=None) -> dict
# deliveries: {ingredient: [(quantity, day_index), ...]}  already ordered, not yet in inventory.csv
# returns {"orders": {supplier: [line]}, "warnings": [str], "late": [late]}
# line: ingredient, quantity, unit, shortfall, stock, minimum_applied,
#       needed_from (first day index the new delivery covers), lead_time_days
# late: ingredient, quantity, unit, first_day
#       = shortage that falls before a new order could arrive. Also listed in warnings.
purchase_orders(prep_by_day, **tables) -> dict          # orders only, as before
stock_status(prep_by_day, inventory=None, needs=ingredient_needs, deliveries=None) -> {name: colour}
# colour meanings are unchanged: green = covers all days, yellow = covers today, red = cannot cover today.
# "covers" includes recorded deliveries.
```

## Recorded orders (`src/pending.py`)

Orders the manager has placed that have not arrived. They stop the plan from ordering them again.

```python
PENDING_PATH = config.DATA_DIR / "local" / "pending_orders.csv"   # git-ignored
FIELDS = ("ingredient", "quantity", "arrival_date")
# a row: {"ingredient": str, "quantity": float, "arrival_date": date}
load_pending(path: Path | None = None) -> list[dict]     # missing file -> []
save_pending(rows: list[dict], path: Path | None = None) -> None   # validates, replaces the file
add_order(lines: list[dict], today: date, path: Path | None = None) -> None
# appends one row per order line, arrival_date = today + line["lead_time_days"]
to_deliveries(rows: list[dict], today: date) -> tuple[dict[str, list[tuple[float, int]]], list[str]]
# (deliveries for purchase_plan, warnings). A row with arrival_date before today is not counted
# and gets a warning: if it arrived, update inventory.csv and remove the row; if it is late, change the date.
```

`path=None` means `PENDING_PATH`, read when the function is called. Bad rows raise `ValueError`
naming the row: unknown ingredient (not in `inventory.csv`), quantity not a finite number above 0,
or a missing or invalid date.

## Staffing assumptions (`src/shifts.py`)

`data/demo/staffing_demo.csv` (columns `rule,value,unit`) holds demo values the project owner
approved on 2026-11-28. **No business has confirmed them.**

| rule | value |
| --- | --- |
| `guests_per_server` | 20 (per shift) |
| `pizzas_per_cook_hour` | 30 |
| `drinks_per_bar_staff` | 60 (drinks in the busiest hour) |
| `lunch_share` | 0.35 (dinner gets the rest) |
| `peak_hour_share` | 0.40 (of a shift's pizzas and drinks) |

```python
DEMO_PATH = config.DATA_DIR / "demo" / "staffing_demo.csv"

@dataclass(frozen=True)
class Assumptions:
    rules: dict[str, float]      # the three ratios plan_staff needs
    lunch_share: float
    peak_hour_share: float
    ratios_confirmed: bool       # True only when the ratios come from data/master/rules.csv

load_assumptions(rules_path: Path | None = None, demo_path: Path | None = None) -> Assumptions
# rules.csv with only its header -> demo ratios. rules.csv with any row -> use load_rules (strict:
# a partly filled or bad file raises MissingDataError, never a silent fallback to demo values).
# lunch_share and peak_hour_share always come from the demo file; each must be between 0 and 1.
plan_day_staff(guests: int, pizzas: int, drinks: int, assumptions: Assumptions)
    -> {"Lunch": {"service", "kitchen", "bar"}, "Dinner": {...}}
# per shift: shift guests = guests x share; peak pizzas and drinks = shift total x peak_hour_share.
# Round those demands up (after round(x, 6)) and pass them to src.staffing.plan_staff.
```

## Email draft (`src/email_draft.py`)

```python
draft_email(supplier: str, lines: list[dict], to: str = "", today: date | None = None) -> str
```

Plain text: a "DRAFT - not sent" first line, `To:` and `Subject:`, one line per ingredient with
quantity and unit, the date it is needed from (`today + needed_from`), and a request to confirm the
delivery date. No restaurant name or other invented details. Empty `lines` raises `ValueError`.
Nothing is ever sent.

## Weekly plan (`src/planner.py`) and app

```python
plan_week(today, bookings: dict[date, int], events: set[date], pending: list[dict],
          forecast=model.predict, weather=get_weather, warn=model.forecast_warnings,
          inventory: dict | None = None) -> dict   # inventory replaces the committed table (scenarios)
# warn is called as warn(day, booked_guests, days_ahead)
```

Seven days from `today`. Prep and staffing use the expected forecast (with the upper forecast shown
for a busy day). Orders and stock status use the upper forecast, as safety stock.
