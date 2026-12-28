"""SoMark OXR-1.0 remote engine adapter (DOCFOLD-8).

Calls a running OXR server (``oxr serve`` / the OXR docker image) through its
SoMark-compatible ``POST /v1/parse/sync`` endpoint.

Environment variables:
    DOCFOLD_OXR_URL      Base URL including ``/v1``, e.g. ``http://localhost:8000/v1``
    DOCFOLD_OXR_API_KEY  Sent as the ``api_key`` form field (self-hosted: any value)

OXR is under the "OXR Open Source License" (Apache-2.0 plus a USD 2M
funding/revenue threshold and a "Powered by SoMark OXR" attribution duty when
serving third parties). See https://github.com/SoMarkAI/OXR/blob/main/LICENSE
"""

from __future__ import annotations

import asyncio
import json
import mimetypes
import os
import time
from pathlib import Path
from typing import Any

from docfold.engines.base import (
    BoundingBox,
    DocumentEngine,
    EngineCapabilities,
    EngineResult,
    OutputFormat,
)

_SUPPORTED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "bmp", "tiff", "tif", "webp"}


class OXREngine(DocumentEngine):
    """Adapter for a self-hosted SoMark OXR server."""

    auto_select = False

    def __init__(
        self, base_url: str | None = None, api_key: str | None = None, *, timeout: int = 300
    ) -> None:
        self._base_url = base_url
        self._api_key = api_key
        self._timeout = timeout

    @property
    def base_url(self) -> str:
        return (self._base_url or os.getenv("DOCFOLD_OXR_URL") or "").rstrip("/")

    @property
    def name(self) -> str:
        return "oxr"

    @property
    def supported_extensions(self) -> set[str]:
        return _SUPPORTED_EXTENSIONS

    @property
    def capabilities(self) -> EngineCapabilities:
        return EngineCapabilities(
            bounding_boxes=True, table_structure=True, heading_detection=True, reading_order=True
        )

    def is_available(self) -> bool:
        return bool(self.base_url)

    async def process(
        self, file_path: str, output_format: OutputFormat = OutputFormat.MARKDOWN, **kwargs: Any
    ) -> EngineResult:
        start = time.perf_counter()
        data = await asyncio.get_running_loop().run_in_executor(None, self._call, file_path)
        outputs = data["result"]["outputs"]
        pages = outputs.get("json", {}).get("pages", [])
        if output_format == OutputFormat.JSON:
            content = json.dumps(outputs.get("json", {}), ensure_ascii=False)
            fmt = OutputFormat.JSON
        else:
            content, fmt = outputs.get("markdown", ""), OutputFormat.MARKDOWN
        return EngineResult(
            content=content,
            format=fmt,
            engine_name=self.name,
            pages=data.get("metadata", {}).get("page_num") or len(pages) or None,
            bounding_boxes=_boxes(pages),
            metadata={"server": data.get("metadata", {}), "task_id": data.get("task_id")},
            processing_time_ms=int((time.perf_counter() - start) * 1000),
        )

    def _call(self, file_path: str) -> dict[str, Any]:
        import requests

        mime = mimetypes.guess_type(file_path)[0] or "application/octet-stream"
        with open(file_path, "rb") as f:
            resp = requests.post(
                f"{self.base_url}/parse/sync",
                files={"file": (Path(file_path).name, f, mime)},
                data={
                    "api_key": self._api_key or os.getenv("DOCFOLD_OXR_API_KEY") or "docfold",
                    "output_formats": ["markdown", "json"],
                },
                timeout=self._timeout,
            )
        resp.raise_for_status()
        body = resp.json()
        if body.get("code") != 0 or not body.get("data"):
            raise RuntimeError(f"OXR error {body.get('code')}: {body.get('message')}")
        return body["data"]


def _boxes(pages: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
    boxes = []
    for page in pages:
        n = page.get("page_num", 0) + 1
        size = page.get("page_size", {})
        for i, block in enumerate(page.get("blocks", [])):
            boxes.append(BoundingBox(
                type=block.get("type", ""), bbox=block.get("bbox", []), page=n,
                text=block.get("content", ""), id=f"p{n}-b{block.get('idx', i)}",
                page_width=size.get("w"), page_height=size.get("h"),
            ).to_dict())
    return boxes or None
