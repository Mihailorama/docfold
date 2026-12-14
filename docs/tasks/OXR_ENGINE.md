---
purpose: "SoMark OXR-1.0 as an optional remote engine"
status: "DONE"
priority: "P2"
created: "2026-12-12"
---

# Feature: OXR engine (DOCFOLD-8)

Plane: [DOCFOLD-8](https://tasks.aiagentlbs.com/sg/browse/DOCFOLD-8/). Follow-ups: release [DOCFOLD-33](https://tasks.aiagentlbs.com/sg/browse/DOCFOLD-33/), license review [DOCFOLD-34](https://tasks.aiagentlbs.com/sg/browse/DOCFOLD-34/).

## Problem
[SoMark OXR-1.0](https://github.com/SoMarkAI/OXR) is a 1.3B document parser
(layout model + recognition with reading order, 13 block types with boxes:
tables, formulas, chemistry, code). docfold has no adapter for it.

## Proposed Solution
`OXREngine(base_url=None, api_key=None, timeout=300)` in
`engines/oxr_engine.py`. It POSTs the file as multipart to
`{base_url}/parse/sync` with `output_formats=markdown,json`. That is the
SoMark-compatible API that the OXR docker image (`oxr serve`) exposes.
`base_url` comes from `DOCFOLD_OXR_URL` (e.g. `http://localhost:8000/v1`) and
`api_key` from `DOCFOLD_OXR_API_KEY` (a self-hosted server accepts any value).

The engine maps:
- `data.result.outputs.markdown` to `content` (JSON output: the `outputs.json` pages).
- every `pages[].blocks[]` to a `BoundingBox`. `bbox` is in the rendered page
  image's pixels, and `page_width`/`page_height` carry that image size.
- `metadata.page_num` to `pages`.
- a body `code != 0` (HTTP 200 with an error) to a `RuntimeError`.

Registered in the CLI router but in no extension priority list. It is never
picked by default, only by `--engine oxr` or an explicit `allowed_engines`.

No default URL. The vendor's free API (free-oxr.somark.ai) is a third-party
service, so sending documents there has to be the user's explicit choice.

## License
"OXR Open Source License" = Apache-2.0 plus terms that take precedence:
- a written commercial license is needed above USD 2M total funding or annual
  revenue (with affiliates).
- serving third parties without one requires a visible "Powered by SoMark OXR"
  link to the repo.

This adapter contains no OXR code. The terms bind whoever runs the model. The
README engine table states them.

## Test Plan
- [x] request (multipart fields) and result mapping against a local HTTP server
- [x] body error code -> RuntimeError
- [x] availability from env, not in router priority lists

```bash
pytest tests/engines/test_oxr_engine.py -v
```

## Out of Scope
- Async endpoint (`/parse/async`). Sync is enough for a self-hosted server.
- Benchmark run vs PaddleOCR-VL / MinerU / GLM-OCR (GPU E2E, DOCFOLD-1).

## E2E (2026-12-12)
Against the vendor's free API with synthetic PDFs (no user data): an English
page (title, paragraph, a table drawn as loose text) came back as Markdown with
an HTML table and 3 typed boxes in 4.9 s. A Russian invoice line was read
character for character. Scans and a self-hosted GPU run remain for DOCFOLD-1.
