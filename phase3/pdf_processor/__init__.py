"""
Phase 3 — PDF Processor public API.

from phase3.pdf_processor import PdfProcessor, DocumentResult
"""
from .processor import PdfProcessor
from .schema import (
    DocumentResult, PageResult, TextBlock, BBox,
    PageType, DocStatus, Language,
)
from .ocr_interface import OcrEngineRegistry

__all__ = [
    "PdfProcessor",
    "DocumentResult", "PageResult", "TextBlock", "BBox",
    "PageType", "DocStatus", "Language",
    "OcrEngineRegistry",
]
