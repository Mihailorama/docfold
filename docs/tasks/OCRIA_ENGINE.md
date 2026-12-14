---
purpose: "OCRia-nano-1.5 (LiteParse CPU models) as an opt-in engine"
status: "DONE"
priority: "P2"
created: "2026-12-14"
---

# Feature: OCRia engine (DOCFOLD-29)

Plane: [DOCFOLD-29](https://tasks.aiagentlbs.com/sg/browse/DOCFOLD-29/). Follow-ups: release [DOCFOLD-33](https://tasks.aiagentlbs.com/sg/browse/DOCFOLD-33/), license review [DOCFOLD-34](https://tasks.aiagentlbs.com/sg/browse/DOCFOLD-34/).

## Problem
LlamaIndex shipped OCRia-nano-1.5 (32M params, CPU, ONNX) as LiteParse's own
OCR, table and layout backend. Once `lit models pull ocria-nano` has run,
LiteParse makes it the default, so docfold's `liteparse` engine would switch
models (and license terms) silently.

## Proposed Solution
`LiteParseEngine(ocr_backend="tesseract")` always passes `--ocr-backend`.
`ocr_backend="ocria-nano"` names the engine `ocria` and drops
`--ocr-language` (OCRia detects scripts per line). The CLI registers both. The
`ocria` engine is in no priority list.

## License (read 2026-12-14)
Modified Open RAIL-M. No use above USD 2M revenue or funding, and no use in a
"Competing Service" (any parsing/OCR/extraction product competing with
LlamaParse/LlamaCloud), except Research Purposes (benchmarks included).
docfold does not ship the model, the user pulls it.

## Test Plan
- [x] `liteparse` pins tesseract. `ocria` passes `ocria-nano`, no `--ocr-language`
- [x] `ocria` is in no router priority list

## E2E (2026-12-14, lit 2.23.4, ocria-nano@1.5.0)
A synthetic Russian КС-2 page, rasterized at 200 dpi. Tesseract (rus) read
it all, OCRia misread "КС" as Latin "KC", lost "м3" in the table and returned
Latin "M2". Time: OCRia 5.1 s vs 2.1 s, including model load. One page is no
benchmark. The real-document run below reverses the picture.

## Benchmark on real КС-2/КС-3 (2026-12-14)
Documents: Mike's Drive, 66 PDFs. Processed locally, never committed or uploaded.
lit 2.23.4 run on 12 CPU cores, one process per file, model load included.

- **A. 11 pages that have a text layer**, rasterized at 200 dpi. The text layer
  is the reference.
- **B. 14 real scans (25 pages) whose file name holds the act total.** The
  check is whether that total appears in the OCR text.

| | Tesseract rus, 150 dpi | Tesseract rus, 250 dpi | OCRia-nano-1.5, 250 dpi |
|---|---:|---:|---:|
| A: amounts (`1 234,56`) recalled | 21% | 51% | **97%** |
| A: words recalled (order-free) | 52% | 61% | 61% |
| A: s/page, median | 4.9 | 6.0 | 7.4 |
| B: act total found | 11/14 | 12/14 | **13/14** |
| B: s/page | 3.6 | 5.6 | 6.5 |

Character error rate is not reported. Edit distance against the text layer
penalises table reading order, so it came out at 0.6-0.9 for all three and
ranked nothing.

**Recommendation: optional, not default.** For КС documents the amounts are
the payload, and OCRia keeps them far better than Tesseract at the same CPU
cost class. It is 1.2-1.8x slower per page, and its license bars competing
services (DOCFOLD-34). Not compared here: Marker, PP-OCR and LightOnOCR, which
need the GPU run in DOCFOLD-1.
