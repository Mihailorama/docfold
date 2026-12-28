---
purpose: "Count table cells at their original positions when scoring extraction"
status: "IMPLEMENTED"
priority: null
created: "2026-12-28"
---

# Table F1 by cell position

[DOCFOLD-40 · Table F1 accuracy](https://tasks.aiagentlbs.com/sg/browse/DOCFOLD-40/)

## Problem

Comparing distinct cell strings gives full credit for swapped columns, reordered
rows and missing copies of repeated values. This hides extraction errors.

## Proposed Solution

Pair tables in document order so that moving content between tables affects the
score. Compare normalized text at matching row and column indices. Compute F1
as twice the number of matches divided by the total cell count on both sides.
This counts each occurrence once, including cells in extra or missing tables.

## Affected Files

- `src/docfold/evaluation/metrics.py` — replace the flattened string comparison.
- `tests/evaluation/test_metrics.py` — add positional regression cases.

## Test Plan

### Unit / Functional Tests

Check swapped columns, rows and tables, repeated values, and extra or missing tables.
Run `nice -n 10 python -m pytest -q tests/evaluation/test_metrics.py` with `PYTHONPATH=src`.

### Integration / E2E Tests

Score extracted CSV rows through the public API and check the score in an
evaluation report serialized to JSON.

### Verification

All six new tests failed before the fix. All 25 metric tests passed afterwards.
The CSV check scored a column swap at 0.0 and preserved a partial score of 2/3
in the JSON report.

## Edge Cases

Two empty table lists score 1.0 and just one empty list scores 0.0. Two nonempty
lists with no cells score 1.0. Unequal row lengths leave unmatched cells in the
denominator. Keep the existing case and whitespace normalization.

## Out of Scope

Best-match table alignment and changes to the metrics computed by the runner.
