"""Page-relative source highlights (DOCFOLD-6)."""

import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import docfold
from docfold.engines.azure_docint_engine import AzureDocIntEngine
from docfold.engines.camelot_engine import CamelotEngine
from docfold.engines.google_docai_engine import GoogleDocAIEngine
from docfold.engines.opendataloader_engine import OpenDataLoaderEngine
from docfold.engines.pymupdf_engine import PyMuPDFEngine
from docfold.engines.textract_engine import TextractEngine
from docfold.split import cut_pages
from docfold.utils.pre_analysis import _pdf_page_sizes

from .test_opendataloader_engine import _fake_convert_factory, _odl_json
from .test_router_supplement import Eng, _router


@pytest.fixture
def pdf(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    path = tmp_path / "source.pdf"
    with pymupdf.open() as doc:
        doc.new_page(width=200, height=300)
        page = doc.new_page(width=400, height=800)
        page.insert_text((100, 200), "Example")
        page = doc.new_page(width=400, height=800)
        page.insert_text((100, 200), "Rotated")
        page.set_rotation(90)
        doc.save(path)
    return str(path)


@pytest.mark.parametrize(
    "size",
    [
        {},
        {"page_width": 2},
        {"page_height": 2},
        {"page_width": 0, "page_height": 2},
        {"page_width": 2, "page_height": -1},
        {"page_width": float("nan"), "page_height": 2},
    ],
)
def test_unusable_size(size):
    assert docfold.bbox_fractions({"bbox": [0, 0, 1, 1], **size}) is None


def test_fractions_clip_to_page_without_changing_source():
    box = {"bbox": [-2, 20, 50, 201], "page_width": 100, "page_height": 200}
    assert docfold.bbox_fractions(box) == [0, 0.1, 0.5, 1]
    assert box["bbox"] == [-2, 20, 50, 201]


async def test_cut_and_rotated_text_use_extraction_page_size(pdf):
    assert cut_pages(pdf, "2-3") == 2
    result = await PyMuPDFEngine().process(pdf)
    first, rotated = result.bounding_boxes
    assert (first["page"], rotated["page"]) == (1, 2)
    assert (rotated["page_width"], rotated["page_height"]) == (400, 800)
    for box in (first, rotated):
        x0, y0, x1, y1 = docfold.bbox_fractions(box)
        assert x0 == pytest.approx(0.25) and x1 > x0
        assert y0 < 0.25 < y1


async def test_opendataloader_nested_box_survives_supplement(pdf, monkeypatch):
    node = {"page number": 2, "bounding box": [100, 400, 300, 600], "content": "Example"}
    fake = _fake_convert_factory(_odl_json(3, [{"kids": [node]}]))
    monkeypatch.setattr("docfold.engines.opendataloader_engine._convert", fake)
    engine = OpenDataLoaderEngine()
    result = await engine.process(pdf)
    marker = Eng("marker", content="layout", boxes=result.bounding_boxes)
    merged = await _router(marker).process(pdf, supplement_engine="marker")
    (box,) = merged.bounding_boxes
    assert box["bbox"] == [100, 200, 300, 400]
    assert (box["page"], box["page_index"]) == (2, 1)
    assert docfold.bbox_fractions(box) == [0.25, 0.25, 0.75, 0.5]

    (raw,) = (await engine.process("missing.pdf")).bounding_boxes
    assert raw["bbox"] == node["bounding box"]
    assert "page_width" not in raw and "page_height" not in raw
    assert docfold.bbox_fractions(raw) is None


@pytest.mark.parametrize("native_size", [True, False])
async def test_camelot_table_and_box_share_size(pdf, monkeypatch, native_size):
    table = Mock(
        page=2,
        _bbox=(100, 400, 300, 600),
        accuracy=95,
        pdf_size=(400, 800) if native_size else None,
    )
    table.df.values.tolist.return_value = [["Item"], ["Example"]]
    monkeypatch.setitem(sys.modules, "camelot", Mock(read_pdf=Mock(return_value=[table])))
    if native_size:
        monkeypatch.setitem(sys.modules, "pymupdf", None)
    result = await CamelotEngine().process(pdf)
    for box in (result.tables[0], result.bounding_boxes[0]):
        assert box["bbox"] == [100, 200, 300, 400]
        assert (box["page_width"], box["page_height"]) == (400, 800)


async def test_textract_native_fractions(pdf, monkeypatch):
    rect = {"Left": 0.25, "Top": 0.25, "Width": 0.5, "Height": 0.25}
    block = {"BlockType": "LINE", "Geometry": {"BoundingBox": rect}, "Page": 2}
    sdk = Mock()
    sdk.client.return_value.analyze_document.return_value = {"Blocks": [block]}
    monkeypatch.setitem(sys.modules, "boto3", sdk)
    (box,) = (await TextractEngine().process(pdf)).bounding_boxes
    assert box["bbox"] == rect and box["page"] == 2
    assert (box["page_width"], box["page_height"]) == (1, 1)
    assert docfold.bbox_fractions(box) == [0.25, 0.25, 0.75, 0.5]


async def test_google_normalized_polygon(pdf, monkeypatch):
    vertices = [SimpleNamespace(x=x, y=y) for x, y in [(0.75, 0.4), (0.25, 0.5), (0.3, 0)]]
    layout = Mock(text_anchor=None, confidence=0.8)
    layout.bounding_poly.normalized_vertices = vertices
    page = Mock(page_number=2, paragraphs=[Mock(layout=layout)], tables=[])
    sdk = Mock()
    client = sdk.DocumentProcessorServiceClient.return_value
    client.process_document.return_value.document = Mock(pages=[page], text="Example")
    monkeypatch.setitem(sys.modules, "google.cloud", SimpleNamespace(documentai=sdk))
    (box,) = (await GoogleDocAIEngine().process(pdf)).bounding_boxes
    assert box["vertices"] == [vars(v) for v in vertices]
    assert box["bbox"] == [0.25, 0, 0.75, 0.5]
    assert (box["page_width"], box["page_height"]) == (1, 1)
    assert docfold.bbox_fractions(box) == box["bbox"]


async def test_azure_polygon_uses_matching_page(pdf, monkeypatch):
    polygon = [6, 4, 2, 5, 3, 2.5, 5, 3]
    region = Mock(page_number=2, polygon=polygon)
    paragraphs = [
        SimpleNamespace(content="value", role=None, bounding_regions=regions)
        for regions in ([region], [])
    ]
    pages = [Mock(page_number=2, width=8, height=10), Mock(page_number=1, width=9, height=12)]
    sdk = Mock()
    poller = sdk.DocumentIntelligenceClient.return_value.begin_analyze_document.return_value
    poller.result.return_value = Mock(pages=pages, paragraphs=paragraphs, tables=[], content="")
    monkeypatch.setitem(sys.modules, "azure.ai.documentintelligence", sdk)
    monkeypatch.setitem(sys.modules, "azure.core.credentials", Mock())
    box, missing = (await AzureDocIntEngine().process(pdf)).bounding_boxes
    assert box["polygon"] == polygon and box["page"] == 2
    assert box["bbox"] == [2, 2.5, 6, 5]
    assert docfold.bbox_fractions(box) == [0.25, 0.25, 0.75, 0.5]
    assert docfold.bbox_fractions(missing) is None


@pytest.mark.parametrize("rect", [[1, 2, 3], {"Top": 0.1, "Left": 0.1}])
def test_incomplete_rectangle_has_no_highlight(rect):
    box = {"bbox": rect, "page_width": 10, "page_height": 20}
    assert docfold.bbox_fractions(box) is None


def test_page_size_is_withheld_when_pdf_space_differs_from_the_page(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    path = tmp_path / "odd.pdf"
    with pymupdf.open() as doc:
        for _ in range(4):
            doc.new_page(width=400, height=800)
        doc[1].set_rotation(90)
        doc[2].set_cropbox(pymupdf.Rect(0, 100, 400, 800))
        doc[3].set_mediabox(pymupdf.Rect(50, 50, 450, 850))
        doc.save(path)
    assert _pdf_page_sizes(str(path)) == {1: (400, 800)}
