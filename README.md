# AI demand and inventory planner for a pizza restaurant

Forecast the number of guests, then derive staffing, prep, stock needs and supplier orders.

**Status:** the synthetic data (Phase 1) and the guest forecast (Phase 2) are built and await team review.
See the [evaluation](docs/evaluation.md). Phase 3 has started with the prep list (`python -m src.prep`,
dummy forecast numbers). Staffing, ordering and the rest of the dashboard are not built yet. See [docs/decisions.md](docs/decisions.md),
[docs/tasks.md](docs/tasks.md) and the [data description](data/README.md).
The full plan, phases and team roles are in [restaurant_ai_project_plan.md](restaurant_ai_project_plan.md).

## Run it

Needs Python 3.10 to 3.12, and Node.js for the checks.

```
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app/streamlit_app.py
```

## Assistant chat

Ask the planner in German or English in a Siri-style chat in the browser. It is text only: the page has
no microphone and no spoken answers. The language model (Claude Haiku 5.5 when `ANTHROPIC_API_KEY` is set,
else Ollama with `qwen2.5:7b`) never says a number itself: it picks a tool and copies the manager's words,
and the answer is built from the tool results in `src/voice/speech.py`.

```
pip install -r requirements-voice.txt
ollama pull qwen2.5:7b             # only needed without an API key, or as the fallback
python -m app.voice_server         # then open http://127.0.0.1:8765
python -m src.voice.agent          # or type to the agent in the terminal
```

`src/voice/stt.py` and `src/voice/tts.py` (speech to text, text to speech) are kept and tested, but the
page does not use them.

What it does now: guest forecast with range, prep list and dough balls, pizza ingredients
running low (today, the weekend or 7 days), deliveries and after-service numbers by voice.
Staffing and orders answer that their rules are not agreed yet; they switch on when Phase 3
fills `PlannerTools.staff_plan` / `staffing_available` in `src/voice/tools.py` and writes
`src/inventory.py` and `src/email_draft.py`. Orders are read back and only saved to
`data/outbox/` after a spoken yes. Nothing is emailed.

Deliveries and actuals go to `data/feedback/` (current stock is `data/master/inventory.csv`
plus those changes). Every turn, tool call and answer is logged to `logs/voice/`. Both stay out of git.

Test set: `data/voice_tests/questions.json` (40 questions, German and English, with the expected
tool call). `python -m src.voice.test_set make-audio` reads them with Piper, quiet and with
made-up kitchen noise; `python -m src.voice.test_set run` scores them and writes
[docs/voice_test_results.md](docs/voice_test_results.md). Put real recordings in
`data/voice_tests/recorded/<id>_quiet.wav` and `<id>_noisy.wav` to score those too.

## Retrain the forecast

```
python -m src.evaluate   # tests on the latest months, rewrites docs/evaluation.md and models/
```

## Check it

```
node checks/all.mjs
python -m unittest discover -s tests -t .
node tools/basic-ci.mjs
```

## Layout

| Path | What it holds | Owner |
| --- | --- | --- |
| `src/data_generator.py`, `src/features.py` | Synthetic data and features | Member 1 |
| `src/model.py` | Guest forecast | Member 2 |
| `src/staffing.py`, `src/prep.py`, `src/inventory.py` | Decision logic | Member 3 |
| `src/email_draft.py`, `app/` | Email draft and dashboard | Member 4 |
| `src/voice/agent.py`, `src/voice/tools.py` | Voice agent: tool calling, follow-ups, confirmation | Member 2 |
| `src/voice/stt.py`, `src/voice/tts.py`, `app/voice_server.py`, `app/voice/` | Voice app | Member 4 |
| `src/voice/speech.py`, `src/voice/feedback.py` | Spoken answers, stock and actuals by voice | Member 3 |
| `data/voice_tests/`, `src/voice/test_set.py` | Spoken test set and its runner | Member 1 |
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
