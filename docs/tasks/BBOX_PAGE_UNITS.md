---
purpose: "Place engine bounding boxes on a review page"
status: "IMPLEMENTED"
priority: "P1"
created: "2027-01-01"
---

# Comparable bounding boxes

[DOCFOLD-6, part 2 — source highlighting](https://tasks.aiagentlbs.com/sg/browse/DOCFOLD-6/)

## Problem

The public type promises PDF points. Some adapters return fractions, pixels or
inches, and some omit dimensions. Dividing by a PDF's point size can put a
highlight on the wrong text.

## Proposed Solution

Keep native values. Pair top-left rectangles with the corresponding page size
in the same units. Expose `docfold.bbox_fractions(box)` for the four ordered
edges on a unit page. Return `None` if the rectangle or usable size is absent.
Preserve existing vendor fields.

| Engine | Unit | Source origin | Evidence | Change |
| --- | --- | --- | --- | --- |
| textract | Page fractions | Top left | [AWS BoundingBox](https://docs.aws.amazon.com/textract/latest/APIReference/API_BoundingBox.html) | Set both dimensions to 1. Convert left/top plus extents to edges for the helper. |
| camelot | PDF points | Bottom left | [PDF coordinates](https://github.com/camelot-dev/camelot/blob/master/camelot/utils.py) in camelot-py, installed 2.0.0 `utils.py` and `parsers/base.py` assigning `table.pdf_size` | Keep the existing flip, add width and use the table's own size when available. |
| trocr | Rendered pixels | Top left | Adapter `split_lines` counts [Pillow rows](https://pillow.readthedocs.io/en/stable/handbook/concepts.html#coordinate-system) before recognition | Already uses the rendered size. |
| azure_docint | PDF inches or image pixels | Top left | [BoundingRegion](https://learn.microsoft.com/en-us/python/api/azure-ai-documentintelligence/azure.ai.documentintelligence.models.boundingregion?view=azure-python) and [DocumentPage](https://learn.microsoft.com/en-us/python/api/azure-ai-documentintelligence/azure.ai.documentintelligence.models.documentpage?view=azure-python) | Bound the polygon and look up its page by number. |
| google_docai | Page fractions | Top left | [Document AI normalized vertices](https://docs.cloud.google.com/document-ai/docs/handle-response) | Bound the vertices on a unit page. |
| liteparse / ocria | 72 dpi viewport | Top left | Installed LiteParse 2.23.4 `dist/lib.d.ts`, WordBox, TextItem and ParsedPage | Already uses viewport size. |
| oxr | Pixels | Top left in sample | [OXR model](https://github.com/SoMarkAI/OXR/blob/main/oxr/pipeline/models.py) and [SoMark response](https://docs.somark.ai/api-reference/endpoint/sync) show header above title and page size. Explicit origin unverified. | Leave unchanged. |
| marker | Page coordinate units | Top left | [Marker JSON](https://github.com/datalab-to/marker#json) and [polygon source](https://github.com/datalab-to/marker/blob/master/marker/schema/polygon.py). Exact hosted units unverified. | Leave page-node dimensions unchanged. |
| pymupdf | Points | Top left, unrotated | [Coordinates](https://pymupdf.readthedocs.io/en/latest/app3.html) and [rotation exception](https://pymupdf.readthedocs.io/en/latest/page.html) | Read size from the text dictionary so rotation never swaps the denominators. |
| opendataloader | PDF points | Bottom left | [Vendor FAQ](https://opendataloader.org/docs/faq) gives left, bottom, right, top. [JSON schema](https://opendataloader.org/docs/reference/json-schema) gives 1-based pages without dimensions. | Read each PDF page's dimensions when possible and flip both y edges. |
| docling | — | — | `docling_engine.py` advertises boxes but omits them from EngineResult | None |
| docling_serve | — | — | `docling_serve_engine.py` returns no boxes | None |
| mineru | — | — | `mineru_engine.py` disables drawing and returns no boxes | None |
| paddleocr | — | — | `paddleocr_engine.py` returns no boxes | None |
| easyocr | — | — | `easyocr_engine.py` discards `_bbox` | None |
| tesseract | — | — | `tesseract_engine.py` returns no boxes | None |
| surya | — | — | `surya_engine.py` retains polygons in its own output only | None |
| vlm_ocr | — | — | `vlm_ocr_engine.py` mentions boxes in prompts only | None |

## Affected Files

- `src/docfold/engines/base.py` and `src/docfold/__init__.py` define and export the helper.
- The six adapters marked for changes above and `src/docfold/utils/pre_analysis.py` supply matching dimensions.
- `tests/engines/test_bbox_page_units.py` covers the contract. `CHANGELOG.md` records the origin correction.

## Test Plan

### Unit / Functional Tests

- [x] Check equivalent units, unusable dimensions and polygon bounds with offline SDK responses.
- [x] Exercise different page sizes, nested nodes, missing files and rotation.
- [x] Check supplement replacement retains page and dimensions. Split ranges refer to the source PDF.
      A PDF rewritten by `cut_pages` starts at page 1 and retains each selected page's size.

### Integration / E2E Tests

- [x] Draw text at known coordinates and compare the resulting fractions with local engines.

On a 600 × 800 point PDF, the first word began at (150, 200), or (0.25, 0.25).
PyMuPDF returned a line starting at x = 0.25 with y spanning 0.2339–0.2545.
LiteParse and its OCRia configuration returned a word at x = 0.25 with y
spanning 0.2358–0.2534. Camelot enclosed the table with edges
[0.2333, 0.1631, 0.7856, 0.3856]. The router kept that box unchanged as
a supplement to PyMuPDF.

### Test Commands

```bash
export PYTHONPATH=src
nice -n 10 python -m pytest tests/engines/test_bbox_page_units.py
nice -n 10 python -m pytest tests/engines/test_{bbox_page_units,base,adapters,liteparse_engine,opendataloader_engine,router_supplement,router}.py \
  tests/test_unlock_camelot.py::test_camelot_engine_with_fake tests/test_unlock_camelot.py::test_camelot_real \
  tests/test_ocr_extras.py::test_trocr_engine_with_fake_model tests/test_split.py::test_cut_pages_keeps_range_and_is_deterministic \
  tests/utils/test_pre_analysis.py::TestPreAnalyzePdf tests/utils/test_pre_analysis.py::test_classify_pages tests/utils/test_pre_analysis.py::test_pdf_metadata
```

## Edge Cases

If the page cannot be measured, retain native coordinates without inventing
dimensions. A bottom-left box then cannot be flipped or displayed. Rotated, cropped or shifted pages count as
unmeasured, because a plain flip would misplace the box. No region
means no rectangle. Page size cannot be inferred from the last text on a page.

## Out of Scope

Adding boxes to engines without them, dependency changes, paid calls and a review UI.
