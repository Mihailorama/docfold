---
purpose: "Show Python users how to convert a PDF to Markdown with Docfold"
status: "IMPLEMENTED"
priority: null
created: "2026-12-28"
---

# [DOCFOLD-37 · PDF to Markdown in Python](https://tasks.aiagentlbs.com/sg/browse/DOCFOLD-37/)

## Problem

The homepage offers an install without a PDF engine. Its example also requires
two engines and shows no output.

## Proposed Solution

Lead with PDF conversion, explain routing and fallback, and show a local
PyMuPDF example with its output. Answer common PDF questions on the page
and in matching FAQPage data.

## Affected Files

- `docs/index.html` contains the metadata, copy button, example and FAQ.
- `README.md` and `pyproject.toml` link to the homepage.
- `tests/test_homepage.py` checks the FAQ against its structured data.

## Test Plan

Run `PYTHONPATH=src python -m pytest -q tests/test_homepage.py` before and
after editing. Run the displayed Python on a generated PDF and compare stdout
with the page. Check the copied install command and package URLs.

### Verification

The test failed before the FAQ was added and passed with all four answers.
The CLI and the Python snippet extracted from the page produced identical
output on a one-page PDF. The sample used an 18-point title and two lines of
body text. The install button copied the displayed PyMuPDF command.

## Edge Cases

The PyMuPDF adapter reads existing text. Image-only scans need OCR, and
fallback on errors requires another eligible engine.

## Out of Scope

Engine changes, tracking, deployment and package publication.
