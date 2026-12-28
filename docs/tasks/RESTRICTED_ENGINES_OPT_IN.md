---
purpose: "Require explicit opt-in for OCRia and OXR"
status: "IMPLEMENTED"
priority: "unverified"
created: "2026-12-28"
---

# Feature: Explicit engine opt-in

[DOCFOLD-36 — keep restricted engines out of automatic routing](https://tasks.aiagentlbs.com/sg/browse/DOCFOLD-36/)

## Problem

The router can select an engine outside its priority lists when no preferred
engine succeeds. Comparison and evaluation also try available engines by
default. This can run OCRia or OXR without the caller opting into their terms.

## Proposed Solution

Default `DocumentEngine.auto_select` to true. Disable it for OXR and the
OCRia backend of LiteParse. Use the same eligibility check for selection,
automatic retries, comparison and evaluation. Keep explicit names working.

## Affected Files

- `src/docfold/engines/{base,liteparse_engine,oxr_engine,router}.py` define and enforce eligibility.
- `src/docfold/evaluation/runner.py` filters defaults before sending hints.
- `README.md` and `src/docfold/cli.py` explain the defaults and opt-ins.
- Router and evaluation tests cover automatic and explicit requests.

## Test Plan

### Unit / Functional Tests
- [x] Check the two restricted adapters and plain LiteParse.
- [x] Skip an available restricted engine when the primary is missing or fails.
- [x] Check default comparison and evaluation, hints, allowed lists and named runs.

### Integration / E2E Tests
- [x] PyMuPDF processed a generated four-page PDF with OCRia and OXR available.
      Neither restricted engine ran during automatic processing, batch or comparison.

### Test Commands
```bash
nice -n 10 env PYTHONPATH=src python -m pytest -q tests/engines/test_router{,_quality_gate}.py tests/evaluation/test_runner.py
```

## Edge Cases

An empty allowed set grants no opt-in. Availability and extension checks
still apply to allowed engines. Priority alone cannot grant permission.

## Out of Scope

License interpretation, changes to engine registration and model installation.
