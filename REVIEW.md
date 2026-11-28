# Pre-PR review

Reviewed: 1cb61c3b5c33bca2761dd78484e72867d8da9036
Date: 2026-11-28
Verdict: PASS
Reviewer: fresh subagent

## Findings
- LOW src/model.py:156 only `days_ahead` is range-checked; an explicit `days_ahead` skips the date check, and past dates count as 0 days ahead
- LOW src/model.py:131 `forecast_week` with a past start uses observed weather that was not known then
- LOW src/model.py:35 the cause given for the flat forecast is per `days_ahead`, but the model pools all rows: 16 of 4492 have over 150 booked guests, and the highest booked-guests split is 147.5. The per-`days_ahead` warning means "unusual at this point", not always "beyond what the model learned"
- LOW src/model.py:143 the two warning texts do not say the history is synthetic; only the caption at the top of the app does
- LOW src/model.py:171 the 300-guest limit is a demo assumption but the error text states it as fact
- LOW src/prep.py:31 nothing checks that the pizza shares add up to 1 (a data test does for the committed menu)
- LOW docs/phase2_interfaces.md:95 a comment about `predict` sits under `forecast_warnings`
- LOW docs/phase2_interfaces.md:3 "Written before the code" no longer holds for the later additions
- LOW src/weather.py:10 imports a private helper from another module
