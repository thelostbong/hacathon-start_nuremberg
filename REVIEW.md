# Pre-PR review

Reviewed: 4426d9fef667813c6093cfd9c07530cd4a9d94ec
Date: 2026-11-28
Verdict: PASS
Reviewer: fresh subagent

## Findings
- LOW src/model.py:121 `forecast_week` does not reject a `start` after today; guard it before the 7-day overview uses it
- LOW src/model.py:113 past dates are accepted as 0 days ahead, and the saved models may have trained on them; the app does not say so
- LOW src/features.py:50 dates before the school holiday file's coverage get no school holiday flag
- LOW src/model.py:155 nothing warns when the guest history is out of date and the lag features start to empty
- LOW app/streamlit_app.py:28 weather is requested before the date is checked
- LOW src/evaluate.py:143 imports inside functions are left over from building the parts in parallel
- LOW tests/test_model.py:81 stray double blank line
