# Pre-PR review

Reviewed: ce15f4a744f7b6f69918b8dcab292f017af87a4f
Date: 2026-11-28
Verdict: PASS
Reviewer: fresh subagent

## Findings
- LOW app/streamlit_app.py:174 arrival counts from the approval date; sending or recording a day late can count goods early or leave the row already overdue
- LOW app/streamlit_app.py:231 a planning error (bad inventory or rules file) also hides approved drafts and the waiting-orders table
- LOW app/streamlit_app.py:199 unsaved edits in the waiting-orders table are dropped without a message if the file changes, for example by recording an order
- LOW app/streamlit_app.py:43 the date-change message does not say that typed bookings are replaced by the example numbers
- LOW tests/test_app.py no test covers "a click approves what was on screen" when the plan is recalculated during that click
- LOW src/phase3_report.py:61 the check named "no order is needed before it can arrive" only checks the days an order line covers; shortages before delivery are counted separately
- LOW app/streamlit_app.py:138 `:g` shows at most 6 significant digits, so large quantities can differ from the draft
- LOW tests/test_planner.py:71 two tests depend on data/master/inventory.csv, so updating stock after a delivery can turn Phase 3 CI red
- LOW src/inventory.py:108 "order later" and surplus warnings ignore the new order, so they can overstate when a delivery arrives after it would
- LOW src/inventory.py:109 with shelf life 0 the advice "order again later" cannot help
- LOW src/inventory.py:138 a missing supplier or unit mismatch gives no shortage amount and no "late" entry
- LOW src/shifts.py:32 extra rows in a filled rules.csv, such as a shift share, are ignored without a message
- LOW README.md:7 reads as if confirmed rules replace all demo values; the shift and busiest-hour shares stay demo values
- LOW docs/decisions.md:22 the stock-age rule is listed among values said to be in staffing_demo.csv
- LOW src/drinks.py:25 shares slightly over 1 can give a few drinks too many on very large totals
