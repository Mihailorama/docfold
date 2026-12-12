"""SoMark OXR remote engine (DOCFOLD-8)."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from docfold.engines.base import OutputFormat
from docfold.engines.oxr_engine import OXREngine

_OK = {
    "code": 0, "message": "ok", "warnings": [],
    "data": {
        "task_id": "t1", "error": None,
        "result": {"file_name": "a.pdf", "outputs": {
            "markdown": "# Title\n\nHello",
            "json": {"pages": [{"page_num": 0, "page_size": {"w": 1000, "h": 1400}, "blocks": [
                {"idx": 0, "type": "Title", "bbox": [10, 20, 300, 60], "content": "Title"},
                {"idx": 1, "type": "Text", "bbox": [10, 80, 900, 120], "content": "Hello"},
            ]}]},
        }},
        "metadata": {"page_num": 1, "file_type": "pdf", "processing_time_ms": 42},
    },
}


class _Server:
    def __init__(self, body):
        self.requests = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                outer.requests.append((self.path, raw))
                data = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass

        self.httpd = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_port}/v1"

    def close(self):
        self.httpd.shutdown()


@pytest.fixture
def pdf(tmp_path):
    p = tmp_path / "a.pdf"
    p.write_bytes(b"%PDF-1.4 test")
    return str(p)


async def test_maps_request_and_result(pdf):
    srv = _Server(_OK)
    try:
        res = await OXREngine(base_url=srv.url).process(pdf)
    finally:
        srv.close()
    path, raw = srv.requests[0]
    assert path == "/v1/parse/sync"
    for field in (b'name="file"', b'name="api_key"', b"markdown", b"json", b"%PDF-1.4 test"):
        assert field in raw
    assert res.engine_name == "oxr"
    assert res.format == OutputFormat.MARKDOWN
    assert res.content == "# Title\n\nHello"
    assert res.pages == 1
    assert res.bounding_boxes[1] == {
        "type": "Text", "bbox": [10, 80, 900, 120], "page": 1, "page_index": 0,
        "text": "Hello", "id": "p1-b1", "page_width": 1000, "page_height": 1400,
    }


async def test_json_output_returns_pages(pdf):
    srv = _Server(_OK)
    try:
        res = await OXREngine(base_url=srv.url).process(pdf, output_format=OutputFormat.JSON)
    finally:
        srv.close()
    assert res.format == OutputFormat.JSON
    assert json.loads(res.content)["pages"][0]["blocks"][0]["type"] == "Title"


async def test_body_error_code_raises(pdf):
    srv = _Server({"code": 1137, "message": "boom", "warnings": [], "data": None})
    try:
        with pytest.raises(RuntimeError, match="1137"):
            await OXREngine(base_url=srv.url).process(pdf)
    finally:
        srv.close()


def test_availability_from_env(monkeypatch):
    monkeypatch.delenv("DOCFOLD_OXR_URL", raising=False)
    assert not OXREngine().is_available()
    monkeypatch.setenv("DOCFOLD_OXR_URL", "http://localhost:8000/v1")
    assert OXREngine().is_available()


def test_never_a_default_engine():
    from docfold.engines import router

    lists = [router._IMAGE_PRIORITY, router._DEFAULT_FALLBACK, *router._EXTENSION_PRIORITY.values()]
    assert all("oxr" not in names for names in lists)
