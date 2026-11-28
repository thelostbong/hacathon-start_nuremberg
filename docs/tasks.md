# Task board

Tick a box in the pull request that finishes the task.

## Phase 0: Kick-off
- [x] Decisions ([decisions.md](decisions.md)), repository, folder structure, README
- [ ] Team reviews and agrees the decisions

## Phase 1: Synthetic dataset
- [x] Member 1: generator, weather and holiday download
- [x] Member 3: menu, recipes, inventory, suppliers
- [x] Member 2: data check (`notebooks/explore.py`)
- [x] Member 4: data folders and loading utilities
- [ ] Each member reviews another member's part

## Phase 2: Guest forecast
- [x] Member 2: baseline, main model, evaluation, 7-day forecast
- [x] Member 1: feature pipeline and weather forecast download
- [x] Member 3: start decision logic with dummy forecast numbers (prep list)
- [x] Member 4: app input form and placeholder outputs
- [ ] Each member reviews another member's part

## Phase 3: Decision logic
- [ ] Member 3: staffing, prep, inventory and ordering
- [ ] Member 2: connect the model and sanity-check numbers
- [ ] Member 4: email draft and integration
- [ ] Member 1: test busy Saturday, rainy Monday, holiday, empty stock

## Phase 4: App
- [ ] Member 4: dashboard
- [ ] Member 2: model loading and retraining
- [ ] Member 3: inventory update after service
- [ ] Member 1: feedback storage

## Voice assistant
- [x] Member 2: agent (`src/voice/agent.py`): tool calling, follow-ups, conversation memory, read-back before orders
- [x] Member 4: voice app (`app/voice_server.py`): push-to-talk, speech to text, text to speech, German and English
- [x] Member 3: spoken answer templates, stock updates and actuals by voice
- [x] Member 1: test set of 40 questions with expected tool calls, synthetic audio
- [ ] Member 1: record the test set (quiet and noisy) and rerun `python -m src.voice.test_set run`
- [ ] Staffing and ordering by voice: waits for Phase 3
- [ ] Each member reviews another member's part

## Phase 5: Finish
- [ ] End-to-end tests of three scenarios
- [ ] Slides, live demo, backup video, final README
