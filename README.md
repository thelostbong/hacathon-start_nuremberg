# AI demand and inventory planner for a pizza restaurant

Forecast the number of guests, then derive staffing, prep, stock needs and supplier orders.

**Status:** Phases 1 to 3 are built and await team review: synthetic data, guest forecast and decision
logic (prep, staffing, stock status, orders and email drafts), all shown in the dashboard.
Staffing uses **unconfirmed demo values** until the team supplies its rules. Nothing is sent or deployed.
See the [evaluation](docs/evaluation.md), [Phase 3 test results](docs/phase3_results.md),
[docs/decisions.md](docs/decisions.md), [docs/tasks.md](docs/tasks.md) and the
[data description](data/README.md).
The full plan, phases and team roles are in [restaurant_ai_project_plan.md](restaurant_ai_project_plan.md).

## Run it

Needs Python 3.10 to 3.12, and Node.js for the checks.

```
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app/streamlit_app.py
```

## Retrain the forecast

```
python -m src.evaluate   # tests on the latest months, rewrites docs/evaluation.md and models/
```

## Check it

```
node checks/all.mjs
python -m unittest discover -s tests -t .
node tools/basic-ci.mjs
python tools/phase_ci.py phase0     # also phase1, phase2, phase3, app
python -m src.phase3_report         # rewrites docs/phase3_results.md
```

## CI

| Workflow | What it checks |
| --- | --- |
| Basic CI | Repository hygiene, the review file on pull requests, and all Python tests |
| Phase CI | One stage per phase, in order (setup, data, forecast, decision logic, app), then a summary that fails unless every stage passed |
| Pipeline | The starter kit's checks. It deploys only the sample `site/`, and only if GitHub Pages is switched on |

A new test file must be added to a stage in `tools/phase_ci.py`, or the setup stage fails.

## Layout

| Path | What it holds | Owner |
| --- | --- | --- |
| `src/data_generator.py`, `src/features.py` | Synthetic data and features | Member 1 |
| `src/model.py` | Guest forecast | Member 2 |
| `src/staffing.py`, `src/master.py`, `src/prep.py`, `src/drinks.py`, `src/inventory.py` | Decision logic | Member 3 |
| `src/email_draft.py`, `src/planner.py`, `src/pending.py`, `src/shifts.py`, `app/` | Email draft, weekly plan, waiting orders, dashboard | Member 4 |
| `data/raw`, `data/generated`, `data/master` | Weather and holidays, synthetic history, business tables | Members 1 and 3 |
| `notebooks/`, `models/`, `tests/` | Exploration, saved models, tests | All |

The restaurant data is synthetic and the menu, stock and suppliers are demo values.
Weather and holidays are real.

## Team workflow

One branch per feature, reviewed by one other member. Before a pull request, run
`/pre-pr-review` in Claude Code. Basic CI rejects a pull request without a passing `REVIEW.md`.

## From the starter kit

This repository starts from [thelostbong/hackathon-starter](https://github.com/thelostbong/hackathon-starter),
based on [dburns2011/anti-slop-starter](https://github.com/dburns2011/anti-slop-starter) by Daniel Burns (MIT).

- `site/` and `cases/` still hold the kit's **sample painting quote helper**. It keeps the checks
  meaningful until the team has restaurant cases that the business has confirmed. If GitHub Pages
  is switched on, that sample is what goes live. Streamlit does not run on GitHub Pages.
- To replace the sample, add confirmed cases to `cases/cases.json`, point `site/` and
  `checks/run-cases.mjs` at the new rules, and have a team member record the retired painting
  cases in `cases/retired.json`.

## Licence

MIT. See [LICENSE](LICENSE).
