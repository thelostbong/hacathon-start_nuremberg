# Pitch notes

## The business

A mid-sized pizzeria in Nuremberg: 70 seats inside, 30 on the terrace, open every day for lunch and
dinner, 10 pizzas and 6 drinks on the menu.

**We did not speak to a restaurant.** The pizzeria is a realistic profile we set up ourselves
([decisions](docs/decisions.md)). Its history, menu, stock and suppliers are synthetic or made up.
The weather (Open-Meteo) and Bavarian public and school holidays are real.

## The admin job

Every day the manager guesses how busy service will be, then works out by hand how many people to
put on each shift, how much dough and mozzarella to prep, and what to order from each supplier.
Suppliers need one to three days' notice, fresh basil keeps three days, and most suppliers have a
minimum order, so the guess has to hold a week ahead. A wrong guess means wasted food and wages, or
running out on a Saturday night.

We have not measured how long this takes a real manager.

## The helper

It forecasts guests for the next 7 days and turns the forecast into a staff plan, a prep list,
stock status and one supplier order draft per supplier, which the manager approves and sends.

It runs locally: `streamlit run app/streamlit_app.py` (see the [README](README.md)). There is no
public live version.

## How we know it works

- **No cases confirmed by a business.** All restaurant numbers are synthetic, so nobody could
  confirm an answer. Instead:
  - The forecast is tested on the latest 6 months it never trained on (184 days). Its average error
    is 11.34 guests, against 12.91 for a simple rule (bookings × usual show-up rate + usual walk-ins).
    [Evaluation](docs/evaluation.md).
  - 226 automated tests, including four planned scenarios: busy Saturday, rainy Monday, public
    holiday and empty stock. [Scenario results](docs/phase3_results.md).
- **One case that failed while we were building:** our first forecast quietly cheated. For a forecast
  made 7 days ahead, "guests booked so far" was calculated from the final bookings of that day, which
  nobody knows a week ahead. An independent review caught it. We changed the data so each booking has
  its own party size and only bookings already made are counted, and added a test. The error 7 days
  ahead rose from 12.29 to 12.62 guests: worse, but honest.
- Another: removing a drink from the menu without changing the other drinks' shares made the planner
  order 113 drinks instead of 150, with no message. Every business table is now checked when it is
  loaded, and that edit is refused.
- **Green pipeline run:** [Phase CI, all five phases passed](https://github.com/thelostbong/hacathon-start_nuremberg/actions/runs/46168081918).
  One stage per phase (setup, data, forecast, decision logic, app). It also failed once, on a library
  version, which the next commit fixed.

## What it does not do yet

- It has never been used by a real restaurant, and no business has confirmed any number in it.
- Staffing uses demo ratios (1 server per 20 guests per shift, 1 cook per 30 pizzas an hour, 1 bar
  person per 60 drinks) and a 35/65 lunch/dinner split. These are our assumptions.
- The likely range is too narrow: it held the real count 72% to 78% of the time instead of 80%.
- Very busy days (over about 150 guests booked) are not forecast reliably. The app warns.
- It does not send orders, connect to a booking system or POS, or know when current stock arrived.
  Deliveries must be added to the stock file by hand.
- It runs on one computer; there is no hosted version.
