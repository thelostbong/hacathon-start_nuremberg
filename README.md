<h1 align="center">Pizzeria Demand Planner</h1>
<p align="center">Forecasts the next 7 days of guests for a Nuremberg pizzeria, then turns them into a staff plan, a prep list and supplier orders.</p>

<p align="center">
  <a href="https://github.com/thelostbong/hacathon-start_nuremberg/actions/workflows/phase-ci.yml"><img alt="Phase CI" src="https://github.com/thelostbong/hacathon-start_nuremberg/actions/workflows/phase-ci.yml/badge.svg"></a>
  <a href="https://github.com/thelostbong/hacathon-start_nuremberg/actions/workflows/basic-ci.yml"><img alt="Basic CI" src="https://github.com/thelostbong/hacathon-start_nuremberg/actions/workflows/basic-ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/github/license/thelostbong/hacathon-start_nuremberg"></a>
</p>
<p align="center">
  <a href="docs/evaluation.md">Forecast evaluation</a> ·
  <a href="docs/phase3_results.md">Scenario tests</a> ·
  <a href="restaurant_ai_project_plan.md">Project plan</a> ·
  <a href="docs/decisions.md">Assumptions</a>
</p>

![Dashboard: summary figures and the 7-day guest chart](docs/assets/dashboard-week.png)

> [!WARNING]
> The restaurant history, menu, stock and suppliers are **synthetic or made up**. Weather (Open-Meteo) and Bavarian holidays are real. Staffing ratios are **demo values no business has confirmed**. Nothing is ever sent to a supplier.

## Overview

A restaurant manager guesses each morning how busy the day will be, then sets the rota, the dough and the orders from that guess. Guess too high and food and wages are wasted; too low and the mozzarella runs out on a Saturday.

The planner forecasts guests for the next 7 days from bookings, weather, holidays and recent weeks (LightGBM, with a low/expected/high range). Rules then turn the forecast into staff per shift, pizzas and ingredients to prep, red/yellow/green stock status, and one order draft per supplier that respects lead time, shelf life and minimum order size.

## Quickstart

Needs Python 3.10 to 3.12. Node.js is only needed for the starter checks.

```bash
git clone https://github.com/thelostbong/hacathon-start_nuremberg.git
cd hacathon-start_nuremberg
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt   # pinned versions
streamlit run app/streamlit_app.py
```

Open http://localhost:8501, check the bookings in the sidebar and choose **Plan the week**.

> [!NOTE]
> The app fetches a weather forecast from Open-Meteo. Offline, it falls back to typical weather for the month and says so.

## Using the dashboard

| Tab | What it shows |
| --- | --- |
| Week | Guests per day with the likely range, dough balls and staff per day |
| Day Plan | Forecast, weather, lunch and dinner staff, pizzas and ingredients to prep |
| Inventory | Stock status per ingredient, and shortages no new order can reach in time |
| Orders | Order lines and an email draft per supplier. Approve a draft, send it yourself, then record it |
| Waiting Orders | Recorded orders not yet delivered, so they are not ordered again (saved locally, not in git) |

## Results

Average error in guests over the latest 6 months (28 May to 27 Nov 2026, 184 days), lower is better. The model never trained on these months. Full report: [docs/evaluation.md](docs/evaluation.md).

| Forecast made | Simple rule | LightGBM |
| --- | --- | --- |
| Same day | 11.88 | 10.18 |
| 3 days ahead | 13.44 | 11.86 |
| 7 days ahead | 14.07 | 12.62 |
| All | 12.91 | 11.34 |

The simple rule is bookings × usual show-up rate + usual walk-ins for that weekday.

**Limits.** The data is synthetic, so these numbers say nothing about a real restaurant. The likely range held the real count 72% to 78% of the time instead of 80%. Test weather was observed weather, not a forecast. Bookings above about 150 guests are not forecast reliably; the app warns when that happens.

## How it is checked

| Check | What it does |
| --- | --- |
| [Phase CI](.github/workflows/phase-ci.yml) | One stage per project phase (setup, data, forecast, decision logic, app), then a summary that fails unless every stage passed. A stage fails on any failing, skipped or expected-failure test, and every test file must belong to a stage |
| [Basic CI](.github/workflows/basic-ci.yml) | JSON validity, secret scan, file size, all Python tests, and on pull requests a passing `REVIEW.md` for the exact commit |
| [Claude Code hook](.claude/settings.json) | Runs `checks/all.mjs` after every edit and before Claude Code may finish |
| [Pipeline](.github/workflows/pipeline.yml) | The starter kit's checks; deploys only the sample `site/`, and only if GitHub Pages is on |

Run the same checks locally:

```bash
python -m unittest discover -s tests -t .      # 226 tests
python tools/phase_ci.py phase3                # or phase0, phase1, phase2, app
python -m src.phase3_report                    # busy Saturday, rainy Monday, holiday, empty stock
python -m src.evaluate                         # retrain; rewrites docs/evaluation.md and models/
```

## Repository structure

```
app/streamlit_app.py       dashboard
src/
  data_generator.py        synthetic history built on real weather and holidays
  features.py, model.py    forecast features and the LightGBM models
  baseline.py, evaluate.py simple rule and the time-based evaluation
  planner.py               connects forecast, prep, staffing, stock and orders for 7 days
  prep.py, drinks.py       pizzas, drinks and ingredients from a guest count
  shifts.py, staffing.py   staff per lunch and dinner shift
  inventory.py             stock use, shelf life, lead time, minimum orders
  pending.py               orders placed but not yet delivered
  email_draft.py           supplier order drafts (never sent)
  table_checks.py          refuses blank, duplicated or inconsistent business tables
data/
  raw/                     real weather and school holidays
  generated/               synthetic daily history and booking curve
  master/                  demo menu, recipes, stock, suppliers; rules.csv for confirmed staffing rules
  demo/                    demo staffing values
models/                    saved LightGBM models (text files)
tests/                     unit, scenario and app tests
tools/phase_ci.py          the per-phase CI stages
docs/                      evaluation, scenario results, interfaces, decisions, tasks
```

## Known gaps

- Staffing runs on demo ratios until the team fills `data/master/rules.csv` with confirmed rules ([how](data/README.md#staffing-rules)).
- Delivered orders must be added to `data/master/inventory.csv` by hand. Stock arrival dates are not recorded.
- No hosting: the app runs locally. `site/` and `cases/` still hold the starter kit's sample painting calculator.
- No real restaurant has confirmed any of the numbers.

## Credits and license

Built by a team of four at a hackathon in Nuremberg, 2026 ([plan and roles](restaurant_ai_project_plan.md)). The Phase 3 decision logic started from samia's branch. Based on [thelostbong/hackathon-starter](https://github.com/thelostbong/hackathon-starter) and [dburns2011/anti-slop-starter](https://github.com/dburns2011/anti-slop-starter) by Daniel Burns. Weather data: [Open-Meteo](https://open-meteo.com/) (CC BY 4.0). School holidays: [OpenHolidays API](https://www.openholidaysapi.org/).

MIT. See [LICENSE](LICENSE).
