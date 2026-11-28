# Rules for working in this project

This project is a small helper for a real business. Wrong answers cost the owner money,
so "looks finished" is not the bar. "The checks pass" is the bar.

## The one rule

Nothing is done until `node checks/all.mjs` says `RESULT: all checks passed`.
Run it yourself before you say you are finished. A hook runs it too.

## How to change the helper

1. A new or changed business rule starts as a case in `cases/cases.json`, with the answer
   the business owner confirmed and who confirmed it in `confirmedBy`.
2. Run the checks and watch the new case fail.
3. Change `site/quote.js` until every case passes.

## What you must not do

- Do not change an `expected` value or delete a case to make a check pass. If a case looks
  wrong, stop and ask the person. Only the business can change a right answer.
- Do not edit `cases/retired.json` or a `confirmedBy` entry yourself. Those record what a
  person in the business agreed to. Ask the person to make that change.
- Do not invent prices, rates, rules or `confirmedBy` entries. If you do not know a rule, ask.
- Do not weaken or remove a check, the hook or the pipeline to get to green.
- Do not leave filler in `site/`: no unfinished markers, no sample text, no promises of
  features that are not there.

## Where things are

- `site/` is what the customer sees. `site/quote.js` holds the business rules.
- `cases/cases.json` holds the real cases and their confirmed answers.
- `checks/` holds the checks. `checks/all.mjs` runs all of them: a self-test, the real cases,
  a comparison with the last saved cases, and the slop scan.
- `.claude/settings.json` wires the hook. `.github/workflows/pipeline.yml` is the pipeline.

## Restaurant planner (Python)

The plan is in `restaurant_ai_project_plan.md`.

- `src/` holds the Python modules, `app/` the Streamlit dashboard, `data/` the tables.
- Python is also done only when `python -m unittest discover -s tests -t .` passes.
  The hook and `node checks/all.mjs` do not run Python.
- The forecast parts follow `docs/phase2_interfaces.md`. After changing data, features or the model,
  run `python -m src.evaluate`. Never tune model settings against the test months.
- Phase 3 follows `docs/phase3_interfaces.md`. `data/demo/staffing_demo.csv` holds demo values the
  project owner approved. Label them as unconfirmed wherever shown. Never copy them into
  `data/master/rules.csv`, which is only for rules the business confirmed.
- Add every new test file to a stage in `tools/phase_ci.py`.
- `predict()` returns `{"guests": int, "low": int, "high": int}`. Agree with the team before changing it.
- `data/master/` and `docs/decisions.md` hold demo assumptions the user asked Claude to choose
  on 2026-11-28. No business has confirmed them. Never present them as real.
- Do not invent staffing ratios or ordering rules beyond the plan without asking.
- Synthetic history in `data/generated/` must be labelled synthetic wherever shown.
  Change it through `src/data_generator.py`, never by hand.
- Supplier emails are drafts. Nothing is sent without the manager's approval.
- `site/` and `cases/` still hold the sample painting helper. Replace them only when the team
  has confirmed restaurant cases.
