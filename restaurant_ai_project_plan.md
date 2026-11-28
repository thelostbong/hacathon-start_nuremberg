# AI Demand & Inventory Planner for a Pizza Restaurant
**Project plan · Team of 4**

---

## 1. Project idea

Predict **how many guests will come** to the restaurant on a given day, then turn that prediction into concrete decisions:

- **Staffing** – how many people in service, kitchen and bar
- **Prep** – how many pizzas (and dough, toppings) to prepare
- **Inventory** – which ingredients are missing for the next 7 days
- **Ordering** – generate a purchase order and an email draft for the supplier

The **guest forecast is the core engine**; staffing, prep and inventory are its outputs. Inventory alone cannot work well without knowing how many people will come, so the reservation data is what makes the system smart.

### System flow

```
Inputs (reservations, date, weather, holidays, events)
        │
        ▼
[1] Guest forecast ──────────► [2] Staffing plan (service / kitchen / bar)
        │
        ▼
[3] Demand (pizzas & drinks per type)
        │
        ▼
[4] Ingredient needs ──► compare with stock ──► [5] Purchase order + email draft
```

### What the user enters (practical use – "solution for today")

| Input | Source |
|---|---|
| Date | User picks it → weekday, month, season derived automatically |
| Number of reservations / reserved guests | User enters (or from booking system) |
| Weather (temperature, rain) | Fetched automatically from a weather API |
| Public / school holiday | Calculated automatically |
| Local events (optional) | User ticks a box |

**What the system predicts:** how many people actually show up + how many walk-ins → total guests.

---

## 2. Team roles (4 people)

| Role | Person | Main responsibility |
|---|---|---|
| **Data Engineer** | Member 1 | Fake dataset generator, weather & holiday data, data pipeline |
| **ML Engineer** | Member 2 | Guest forecast model, evaluation, 7-day forecast |
| **Operations Logic** | Member 3 | Menu, recipes, inventory, suppliers, staffing rules, ordering logic |
| **App & Integration** | Member 4 | Streamlit dashboard, email drafts, connecting all modules, demo |

Everyone reviews each other's work at the end of each phase.

---

## 3. Phases

### Phase 0 – Kick-off & decisions (2–3 days)
**Goal:** agree on scope so nobody builds the wrong thing.

Decisions to make together:
1. **City / Bundesland** – decides holidays and weather data.
2. **Restaurant profile** – number of seats, opening days, lunch + dinner or dinner only, terrace yes/no.
3. **Menu** – ~8–12 pizzas + main drinks.
4. **MVP scope** – recommended order: forecast → prep → inventory → staffing.
5. **Tools** – Python, pandas, scikit-learn / LightGBM, Streamlit, GitHub repo.
6. **Purpose** – course project, hackathon, or real product (affects how much business case to write).

**Deliverables:** shared GitHub repo, folder structure, this plan agreed, task board (e.g. GitHub Projects / Trello).

| Who | Task |
|---|---|
| All | Decisions above, repo setup |
| Member 4 | Create repo, folder structure, README |

---

### Phase 1 – Synthetic dataset (Week 1)
**Goal:** a realistic fake history of 2–3 years that a model can actually learn from.

#### Table 1: `daily_history` (one row per day)

| Column | Description / example |
|---|---|
| `date` | 2025-07-12 |
| `weekday` | Mon–Sun |
| `month`, `season` | 7, summer |
| `is_public_holiday` | German holidays for the chosen Bundesland (Python `holidays` library) |
| `is_school_holiday` | School holiday periods |
| `local_event` | Football match, city festival, Christmas market … |
| `temp_c`, `rain_mm` | **Real** historical weather from Open-Meteo (free API) |
| `reservations_count` | Number of bookings |
| `reserved_guests` | Guests in those bookings |
| `no_shows` | Reserved guests who did not come (usually ~10–20 %) |
| `showed_up` | reserved_guests − no_shows |
| `walk_ins` | Guests without reservation |
| **`total_guests`** | showed_up + walk_ins → **target to predict** |
| `pizzas_sold`, `drinks_sold` | Used to check demand logic |

#### Patterns to build in (so the data is realistic, not random)
- Weekends (Fri/Sat) busier than Mon–Wed
- Summer busier (terrace), January quiet
- Rain reduces walk-ins strongly, reservations slightly
- Holidays and events shift demand
- Higher no-show rate for large groups / bad weather
- Slight yearly growth trend + random noise

#### Booking curve (important for 7-day planning)
For future days, reservations are not final – people are still booking. Store **reservations made so far at X days ahead** (e.g. 7, 3, 1, 0 days before).

Table 2: `booking_curve` → `date`, `days_ahead`, `reservations_so_far`

#### Supporting tables

| Table | Columns |
|---|---|
| `menu` | item, category (pizza/drink), price, share_of_orders |
| `recipes` | item, ingredient, quantity, unit (e.g. Margherita: 250 g dough, 80 g mozzarella, 70 g tomato sauce) |
| `inventory` | ingredient, current_stock, unit, shelf_life_days |
| `suppliers` | ingredient, supplier, lead_time_days, min_order, email |

| Who | Task |
|---|---|
| Member 1 | Generator script for `daily_history` + `booking_curve`, weather & holiday pull |
| Member 3 | `menu`, `recipes`, `inventory`, `suppliers` tables |
| Member 2 | Exploratory analysis – check the data looks realistic (plots by weekday, month, weather) |
| Member 4 | Data folder structure, data loading utilities |

**Deliverables:** CSV files + generator script + short data description.

---

### Phase 2 – Guest forecast model (Week 2)
**Goal:** predict total guests for today and the next 7 days.

1. **Baseline (must beat this):**
   `reservations × average show-up rate + average walk-ins for that weekday`
2. **Main model:** LightGBM or XGBoost using calendar, weather, holiday, event and reservation features.
3. **Separate targets (optional, better explainability):** predict `no_shows` and `walk_ins` separately, then combine.
4. **Prediction range:** quantile regression → e.g. "85–110 guests". Upper value is used for safety stock.
5. **7-day forecast:** use the booking curve feature (`reservations_so_far`, `days_ahead`) + weather forecast.
6. **Evaluation:**
   - Train on older data, test on the most recent months (time-based split, no random split)
   - Metric: MAE (average number of guests the prediction is off by)
   - Compare model vs baseline
   - Feature importance: which factors matter most

| Who | Task |
|---|---|
| Member 2 | Baseline, main model, evaluation, 7-day forecast function |
| Member 1 | Feature engineering pipeline (lags, rolling averages, weather forecast fetch) |
| Member 3 | Starts Phase 3 logic using dummy forecast numbers |
| Member 4 | App skeleton with input form and placeholder outputs |

**Deliverables:** trained model file, `predict(date, reservations)` function, evaluation report.

---

### Phase 3 – Decision logic (Week 3)
**Goal:** turn the guest forecast into staffing, prep and ordering decisions. Mostly rule-based → simple and explainable.

#### 3.1 Staffing
- Service: 1 server per ~20–25 guests per shift
- Kitchen: based on pizzas per peak hour (1 pizzaiolo ≈ 30–40 pizzas/hour)
- Bar: based on expected drinks
- Output example: *"Saturday dinner: 4 service, 3 kitchen, 1 bar"*

#### 3.2 Prep list
- guests × pizzas per guest × menu share → number of each pizza
- Output example: *"Make 60 dough balls, prep 5 kg mozzarella"*

#### 3.3 Inventory check & ordering (7-day horizon)
1. Sum ingredient needs for the next 7 days (forecast × recipes)
2. Compare with current stock
3. Add safety stock using the upper forecast range
4. Respect supplier lead time and shelf life (don't order 7 days of fresh basil)
5. Respect minimum order quantities
6. Output: purchase order per supplier + **email draft – manager approves before sending**

| Who | Task |
|---|---|
| Member 3 | Staffing rules, prep calculation, inventory & ordering logic |
| Member 2 | Connect model output to the logic, sanity-check numbers |
| Member 4 | Email draft template, integrate modules into app |
| Member 1 | Test cases: busy Saturday, rainy Monday, holiday, empty stock |

**Deliverables:** `staffing.py`, `prep.py`, `inventory.py`, test results.

---

### Phase 4 – App & integration (Week 4)
**Goal:** one Streamlit dashboard that a restaurant manager can use.

**Input screen**
- Pick a date, enter reservations
- Weather and holidays filled in automatically

**Output screen**
- Guest forecast with range
- Staff plan per shift
- Prep list
- Inventory status (green / yellow / red per ingredient)
- "Order now" list + email draft (approve button)
- 7-day overview

**Feedback loop**
- After service, manager enters actual guests and ingredients used
- Data is stored → model can be retrained → real data gradually replaces fake data

| Who | Task |
|---|---|
| Member 4 | Dashboard UI, layout, navigation |
| Member 2 | Model loading, retraining function |
| Member 3 | Inventory update after service |
| Member 1 | Data storage (CSV / SQLite) for feedback |

**Deliverables:** working app, runs locally with one command.

---

### Phase 5 – Testing, presentation & business case (final days)
**Goal:** a demo that convinces.

- End-to-end test with 3 scenarios: normal weekday, busy summer Saturday, rainy holiday
- Show the value: model vs baseline accuracy, food waste avoided, staff hours saved (estimated)
- Business case for Germany: staff shortages and food costs are key pain points for restaurants
- Limitations: fake data, rule-based staffing, no POS integration yet
- Next steps: real booking-system integration (e.g. OpenTable, resmio), POS data, automatic supplier ordering

| Who | Task |
|---|---|
| Member 1 | Data & model slides |
| Member 2 | Results & evaluation slides |
| Member 3 | Business case & operations slides |
| Member 4 | Live demo, final README |

**Deliverables:** presentation, demo video (backup), final repo.

---

## 4. Timeline overview

| Phase | Duration | Main output |
|---|---|---|
| 0 – Kick-off | 2–3 days | Decisions, repo, task board |
| 1 – Dataset | Week 1 | Fake data + supporting tables |
| 2 – Forecast model | Week 2 | Guest prediction for today + 7 days |
| 3 – Decision logic | Week 3 | Staffing, prep, inventory, orders |
| 4 – App | Week 4 | Streamlit dashboard |
| 5 – Final | 3–4 days | Testing, presentation, demo |

---

## 5. Suggested repo structure

```
restaurant-ai/
├── data/
│   ├── raw/              # weather, holidays
│   ├── generated/        # daily_history.csv, booking_curve.csv
│   └── master/           # menu, recipes, inventory, suppliers
├── src/
│   ├── data_generator.py
│   ├── features.py
│   ├── model.py
│   ├── staffing.py
│   ├── prep.py
│   ├── inventory.py
│   └── email_draft.py
├── app/
│   └── streamlit_app.py
├── notebooks/            # exploration & evaluation
├── models/               # saved model files
├── tests/
└── README.md
```

---

## 6. Working agreements

- **Weekly sync** (30 min) + short check-in mid-week
- **GitHub:** one branch per feature, pull request reviewed by one other member
- **Interfaces first:** agree early on function inputs/outputs (e.g. `predict()` returns `{"guests": 95, "low": 85, "high": 110}`) so members can work in parallel with dummy data
- **Definition of done:** code runs, is documented, and is reviewed
