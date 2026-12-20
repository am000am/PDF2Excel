"""
Phase 3 — PDF Processor data schemas.

All data classes used by the processor are defined here.
Nothing in this file imports from the existing application.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
import hashlib, os, time


# ── Enumerations ──────────────────────────────────────────────────────────────

class PageType(str, Enum):
    DIGITAL  = "digital"   # pdfplumber extracts usable embedded text
    SCANNED  = "scanned"   # image-only page, needs OCR
    MIXED    = "mixed"     # has some embedded text AND image content
    EMPTY    = "empty"     # no text, no renderable content
    ERROR    = "error"     # could not be processed


class DocStatus(str, Enum):
    OK       = "ok"
    PARTIAL  = "partial"   # some pages failed
    ERROR    = "error"     # all pages failed or document could not be opened


class Language(str, Enum):
    ARABIC   = "arabic"
    ENGLISH  = "english"
    MIXED    = "mixed"
    UNKNOWN  = "unknown"


# ── Block and bounding box ────────────────────────────────────────────────────

@dataclass
class BBox:
    """
    Normalised bounding box — coordinates expressed as fractions of page
    width/height so they remain valid regardless of render resolution.
    x0, y0 = top-left; x1, y1 = bottom-right; all in [0.0, 1.0].
    """
    x0: float
    y0: float
    x1: float
    y1: float

    @classmethod
    def from_pixels(cls, x0: float, y0: float, x1: float, y1: float,
                    page_w: float, page_h: float) -> "BBox":
        return cls(x0 / page_w, y0 / page_h, x1 / page_w, y1 / page_h)

    def to_pixels(self, page_w: float, page_h: float) -> tuple:
        return (self.x0 * page_w, self.y0 * page_h,
                self.x1 * page_w, self.y1 * page_h)

    def to_dict(self) -> dict:
        return {"x0": round(self.x0, 5), "y0": round(self.y0, 5),
                "x1": round(self.x1, 5), "y1": round(self.y1, 5)}


@dataclass
class TextBlock:
    """One atomic unit of extracted text with its location."""
    block_id:   str           # stable: {doc_id}-p{page}-b{index}
    text:       str
    bbox:       BBox
    confidence: float = 1.0   # 1.0 for pdfplumber (exact), 0.0–1.0 for OCR
    source:     str = "pdfplumber"  # "pdfplumber" | "ocr_tesseract" | "ocr_paddleocr_en" | …
    language:   Language = Language.UNKNOWN

    def to_dict(self) -> dict:
        return {
            "block_id":   self.block_id,
            "text":       self.text,
            "bbox":       self.bbox.to_dict(),
            "confidence": round(self.confidence, 4),
            "source":     self.source,
            "language":   self.language.value,
        }


# ── Page representation ───────────────────────────────────────────────────────

@dataclass
class PageResult:
    """Complete result for one page of a PDF document."""
    doc_id:         str
    page_number:    int            # 1-based
    page_type:      PageType
    language:       Language

    # Physical dimensions (from PDF, in points)
    width_pt:       float
    height_pt:      float

    # Rendered image (only set for SCANNED / MIXED pages)
    image_path:     Optional[str]  = None   # path to 200-DPI PNG
    image_width_px: Optional[int]  = None
    image_height_px: Optional[int] = None
    rotation_deg:   int            = 0      # clockwise correction applied

    # Extracted text
    full_text:      str            = ""     # concatenated text of all blocks
    text_blocks:    list = field(default_factory=list)   # list[TextBlock]

    # Status
    status:         str            = "ok"
    error:          Optional[str]  = None
    processing_time_s: float       = 0.0

    @property
    def page_id(self) -> str:
        return f"{self.doc_id}-p{self.page_number:03d}"

    @property
    def has_text(self) -> bool:
        return bool(self.full_text.strip())

    @property
    def block_count(self) -> int:
        return len(self.text_blocks)

    def to_dict(self) -> dict:
        return {
            "page_id":          self.page_id,
            "doc_id":           self.doc_id,
            "page_number":      self.page_number,
            "page_type":        self.page_type.value,
            "language":         self.language.value,
            "width_pt":         round(self.width_pt, 2),
            "height_pt":        round(self.height_pt, 2),
            "image_path":       self.image_path,
            "image_width_px":   self.image_width_px,
            "image_height_px":  self.image_height_px,
            "rotation_deg":     self.rotation_deg,
            "full_text":        self.full_text,
            "block_count":      self.block_count,
            "text_blocks":      [b.to_dict() for b in self.text_blocks],
            "status":           self.status,
            "error":            self.error,
            "processing_time_s": round(self.processing_time_s, 3),
        }


# ── Document result ───────────────────────────────────────────────────────────

@dataclass
class DocumentResult:
    """Complete result for one PDF document."""
    doc_id:          str
    source_path:     str
    filename:        str
    file_hash:       str           # SHA-256 first 16 chars, for stable block IDs
    total_pages:     int
    pages:           list = field(default_factory=list)   # list[PageResult]
    status:          DocStatus = DocStatus.OK
    error:           Optional[str] = None
    processing_time_s: float = 0.0
    created_at:      str = ""

    @property
    def digital_pages(self) -> list:
        return [p for p in self.pages if p.page_type == PageType.DIGITAL]

    @property
    def scanned_pages(self) -> list:
        return [p for p in self.pages if p.page_type == PageType.SCANNED]

    @property
    def all_text(self) -> str:
        """Concatenated text from all pages in order."""
        parts = []
        for p in sorted(self.pages, key=lambda x: x.page_number):
            if p.full_text.strip():
                parts.append(f"[Page {p.page_number}]\n{p.full_text}")
        return "\n\n".join(parts)

    @property
    def all_blocks(self) -> list:
        """All TextBlocks from all pages, in page order."""
        blocks = []
        for p in sorted(self.pages, key=lambda x: x.page_number):
            blocks.extend(p.text_blocks)
        return blocks

    def summary(self) -> dict:
        return {
            "doc_id":           self.doc_id,
            "filename":         self.filename,
            "total_pages":      self.total_pages,
            "digital_pages":    len(self.digital_pages),
            "scanned_pages":    len(self.scanned_pages),
            "total_blocks":     len(self.all_blocks),
            "status":           self.status.value,
            "error":            self.error,
            "processing_time_s": round(self.processing_time_s, 3),
        }

    def to_dict(self) -> dict:
        d = self.summary()
        d.update({
            "source_path": self.source_path,
            "file_hash":   self.file_hash,
            "created_at":  self.created_at,
            "pages":       [p.to_dict() for p in self.pages],
        })
        return d


# ── ID generation ─────────────────────────────────────────────────────────────

def make_doc_id(file_path: str) -> tuple[str, str]:
    """
    Returns (doc_id, file_hash).
    doc_id = first 8 chars of SHA-256 of file content.
    Stable: same file → same doc_id regardless of path.
    """
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    full_hash = h.hexdigest()
    return full_hash[:8], full_hash[:16]


def make_block_id(doc_id: str, page_number: int, block_index: int) -> str:
    return f"{doc_id}-p{page_number:03d}-b{block_index:04d}"
