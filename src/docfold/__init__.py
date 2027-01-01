"""docfold - Turn any document into structured data."""

__version__ = "0.11.1"

from docfold.engines.base import (
    BoundingBox,
    DocumentEngine,
    EngineCapabilities,
    EngineResult,
    OutputFormat,
    bbox_fractions,
)
from docfold.engines.router import BatchResult, EngineRouter, ProgressCallback

__all__ = [
    "BatchResult",
    "BoundingBox",
    "DocumentEngine",
    "EngineCapabilities",
    "EngineResult",
    "EngineRouter",
    "OutputFormat",
    "ProgressCallback",
    "bbox_fractions",
]
