# Data description

**The restaurant data is synthetic.** The weather and holidays are real. Say so wherever the
numbers are shown.

History: 2023-11-01 to 2026-11-27, one row per day, Nuremberg.

## Rebuild

```
python -m src.external_data    # only when the date range changes; needs internet
python -m src.data_generator
python notebooks/explore.py    # writes notebooks/data_overview.png
```

The seed is fixed in `src/config.py`, so the same inputs and package versions give the same files.

## Files

| File | Contents | Source |
| --- | --- | --- |
| `raw/weather.csv` | Daily maximum temperature (°C) and rain (mm) | [Open-Meteo](https://open-meteo.com/) historical API, CC BY 4.0 |
| `raw/school_holidays.csv` | Bavarian school holiday periods | [OpenHolidays API](https://www.openholidaysapi.org/) |
| `generated/daily_history.csv` | One row per day. `total_guests` is the target to predict | Synthetic |
| `generated/booking_curve.csv` | Bookings (`reservations_so_far`) and booked guests (`guests_so_far`) known 7, 3, 1 and 0 days ahead | Synthetic |
| `master/*.csv` | Menu, recipes, stock, suppliers | Made-up demo values |

Public holidays come from the `holidays` Python package while the data is generated.

## Staffing rules

`master/rules.csv` holds only its header. `src/staffing.py` refuses to run until the team adds these
rows. Each needs a number above 0 and the name of whoever confirmed it. Only the team fills this in.

| `rule` | Meaning |
| --- | --- |
| `guests_per_server` | Guests one server looks after in one shift |
| `pizzas_per_cook_hour` | Pizzas one cook makes in an hour |
| `drinks_per_bar_staff` | Drinks one bar person serves in the period passed as `drinks` |

`plan_staff` works on the numbers it is given. For a shift plan, pass one shift's guests and drinks
and the pizzas of its busiest hour. Nothing splits the daily forecast into shifts yet.

## Stock age

`master/inventory.csv` does not say when stock arrived. The ordering code counts its shelf life from
today, so older stock may expire sooner than planned.

## Editing the business tables

Every table in `master/` is checked when it is loaded (`src/table_checks.py`). Blank cells, text or
negative numbers, part days, rows listed twice, two units for one ingredient, or menu shares that do
not add up to 1 per category stop the program with a message naming the row. Use a decimal point.

## Units and conventions

- `local_event` is empty on days without an event. Flags are 0 or 1.
- `no_shows = reserved_guests - showed_up`, and `total_guests = showed_up + walk_ins`.
- Recipe, stock and `min_order` quantities use the ingredient's unit: `g`, `ml` or `pcs`.
- One dough ball is made from the flour, yeast and salt in a pizza's recipe, plus water.
- `share_of_orders` sums to 1 within pizzas and within drinks. Prices are in euros.
- Supplier addresses end in `.example`, so a draft cannot reach anyone.

## Patterns built into the history

Busier Fridays and Saturdays, busier summer and December, quiet January, a terrace bonus on warm
dry days, fewer walk-ins and slightly fewer bookings in rain, more no-shows in rain and with larger
average party size, holiday and event effects, 4% yearly growth, and random noise. The exact
values are in `src/data_generator.py` and `src/events.py`.

## Limits for Phase 2

- A model trained on this data mostly learns the rules above. Its accuracy says nothing about a
  real restaurant.
- Event dates are approximations, and football match days are simulated.
- Event averages are mixed with weekday and season effects (all matches fall on Saturdays).
- The history uses weather that actually happened. A live forecast uses a less accurate weather
  forecast, so real errors will be larger than test errors.
- Do not use `no_shows`, `showed_up`, `walk_ins`, `pizzas_sold` or `drinks_sold` of the predicted
  day as model inputs. They are only known after service.
