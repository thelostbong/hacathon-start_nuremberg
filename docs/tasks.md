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
- [x] Member 3: staffing, prep, inventory and ordering logic (staffing uses demo values until the team confirms rules)
- [x] Member 2: connect the model and sanity-check numbers
- [x] Member 4: email draft and integration
- [x] Member 1: test busy Saturday, rainy Monday, holiday, empty stock
- [ ] Each member reviews another member's part
- [ ] Team supplies confirmed staffing rules

## Phase 4: App
- [ ] Member 4: dashboard
- [ ] Member 2: model loading and retraining
- [ ] Member 3: inventory update after service
- [ ] Member 1: feedback storage

## Phase 5: Finish
- [ ] End-to-end tests of three scenarios
- [ ] Slides, live demo, backup video, final README
