# Phase 0 decisions (2026-11-28)

These are working assumptions chosen to get the team started. No restaurant has confirmed them.
Change any of them as a team. Values the code reads are in `src/config.py` and `data/master/`.

| # | Decision | Choice | Why |
|---|---|---|---|
| 1 | City and state | Nuremberg, Bavaria (`BY`) | Bavaria was given; Nuremberg is the hackathon city |
| 2 | Seats | 70 indoor, 30 terrace | A mid-sized pizzeria |
| 2 | Opening | Every day, lunch and dinner | No closed days keeps the first model simple |
| 2 | Terrace season | April to September, warm and dry days | Gives the weather a visible effect |
| 3 | Menu | 10 pizzas, 6 drinks | See `data/master/menu.csv` |
| 4 | MVP order | Forecast, prep, inventory, staffing | The plan's recommended order |
| 5 | Tools | Python, pandas, scikit-learn / LightGBM, Streamlit, GitHub | From the plan |
| 6 | Purpose | Hackathon | Keep the business case short; the demo matters most |

Public holidays follow the `holidays` library default for Bavaria. It leaves out Assumption Day,
which is not a public holiday in Nuremberg.

## Phase 3 demo assumptions (2026-11-28)

The project owner approved these so the demo can show a staff plan. No business has confirmed them.
Values are in `data/demo/staffing_demo.csv`.

| Assumption | Value | Note |
| --- | --- | --- |
| Servers | 1 per 20 guests per shift | The plan says 20 to 25; the lower figure gives more cover |
| Kitchen | 1 cook per 30 pizzas in the busiest hour | The plan says 30 to 40 |
| Bar | 1 person per 60 drinks in the busiest hour | The plan gives no figure |
| Shifts | 35% lunch, 65% dinner | The data has daily totals only |
| Busiest hour | 40% of a shift | The data has daily totals only |
| Stock age | Shelf life of current stock counts from today | Temporary: arrival dates are not recorded |
