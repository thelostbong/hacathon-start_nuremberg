# Pre-PR review

Reviewed: c0b934f9a0c424410fc515e2c3176721031a21c4
Date: 2026-11-28
Verdict: PASS
Reviewer: fresh subagent

## Findings
- LOW commit 7b26d60 its message says prep reads ratios from rules.csv; only staffing does
- LOW src/staffing.py:29 `describe()` has no caller or test
- LOW data/README.md:55 the table checks described do not cover `rules.csv` (src/master.py checks it), and the one-unit check is for recipes only
- LOW src/table_checks.py:83 when the key cell itself is blank, the message does not identify the row
- LOW src/drinks.py:26 shares slightly over 1 (within tolerance) can give a few drinks too many on totals of about 1000 or more
- LOW src/inventory.py:116 float noise can add 0.001 of a unit to an order
- LOW src/inventory.py:113 with shelf life 0 the advice "order again later" cannot help
- LOW src/inventory.py:130 `purchase_orders()` drops the warnings; a dashboard or email draft must use `purchase_plan()`
- LOW src/inventory.py:81 a missing supplier or unit mismatch skips the spoil warning and gives no shortage amount
- LOW src/master.py:43 spaces after commas in the header give a misleading "missing column" message
- LOW src/inventory.py:56 `purchase_plan` is about 70 lines and should be split
