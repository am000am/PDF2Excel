"""
Phase 3 — OCR engine interface.

Defines the abstract contract that any OCR engine must satisfy.
The PDF Processor calls only this interface — it has no knowledge of
Tesseract, PaddleOCR, or any other specific engine.

Concrete implementations live in phase3/pdf_processor/ocr_engines/.
"""
from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional
from PIL import Image


@dataclass
class OcrWord:
    """One word returned by an OCR engine, with pixel coordinates."""
    text:       str
    x0:         float
    y0:         float
    x1:         float
    y1:         float
    confidence: float = 1.0    # 0.0 – 1.0


@dataclass
class OcrPageResult:
    """Full result of running an OCR engine on one page image."""
    engine_name:  str
    words:        list            # list[OcrWord]
    image_width:  int
    image_height: int
    rotation_applied: int = 0    # degrees
    error:        Optional[str] = None

    @property
    def full_text(self) -> str:
        """Words joined in left-to-right, top-to-bottom reading order."""
        if not self.words:
            return ""
        # Group into lines by vertical proximity
        if not self.words:
            return ""
        sorted_words = sorted(self.words, key=lambda w: (w.y0, w.x0))
        lines = []
        current_line = [sorted_words[0]]
        for w in sorted_words[1:]:
            # Same line if vertical overlap > 50%
            prev = current_line[-1]
            prev_mid = (prev.y0 + prev.y1) / 2
            curr_mid = (w.y0 + w.y1) / 2
            avg_h = max(1, (prev.y1 - prev.y0 + w.y1 - w.y0) / 2)
            if abs(curr_mid - prev_mid) < avg_h * 0.6:
                current_line.append(w)
            else:
                lines.append(current_line)
                current_line = [w]
        lines.append(current_line)
        return "\n".join(
            " ".join(w.text for w in sorted(line, key=lambda w: w.x0))
            for line in lines
        )


class OcrEngine(ABC):
    """Abstract base class for all OCR engines."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable engine identifier, e.g. 'tesseract_eng_ara'."""

    @abstractmethod
    def available(self) -> bool:
        """Return True if the engine is installed and usable right now."""

    @abstractmethod
    def process_image(self, img: Image.Image,
                      language_hint: str = "mixed") -> OcrPageResult:
        """
        Run OCR on a PIL Image.

        language_hint: "arabic" | "english" | "mixed" | "unknown"
        Returns OcrPageResult — never raises; errors go into result.error.
        """

    def process_page_from_pdf(self, pdf_path: str, page_index: int,
                               dpi: int = 200,
                               language_hint: str = "mixed") -> OcrPageResult:
        """
        Default implementation: render PDF page → process_image.
        Engines may override this for efficiency.
        """
        import pdfplumber
        try:
            with pdfplumber.open(pdf_path) as pdf:
                img = pdf.pages[page_index].to_image(resolution=dpi).original.convert("RGB")
        except Exception as e:
            return OcrPageResult(
                engine_name=self.name, words=[], image_width=0, image_height=0,
                error=f"PDF render failed: {e}"
            )
        return self.process_image(img, language_hint)


# ── Registry ──────────────────────────────────────────────────────────────────

# Global engine store — shared across all import paths via this module-level dict.
# OcrEngineRegistry methods all operate on this single dict.
_GLOBAL_ENGINE_STORE: dict = {}


class OcrEngineRegistry:
    """
    Manages available OCR engines and selects the best one at runtime.
    New engines register themselves here; the processor queries here.
    Uses a module-level store so the registry is shared regardless of
    which sys.path caused this module to be imported.
    """

    @classmethod
    def register(cls, engine: OcrEngine) -> None:
        _GLOBAL_ENGINE_STORE[engine.name] = engine

    @classmethod
    def get(cls, name: str) -> Optional[OcrEngine]:
        return _GLOBAL_ENGINE_STORE.get(name)

    @classmethod
    def available_engines(cls) -> list[str]:
        return [n for n, e in _GLOBAL_ENGINE_STORE.items() if e.available()]

    @classmethod
    def best_for(cls, language_hint: str = "mixed") -> Optional[OcrEngine]:
        """
        Return the best available engine for the given language hint.
        Priority order (from Phase 1/2 benchmark findings):
          English/mixed  → paddleocr_en > tesseract > any
          Arabic         → paddleocr_ar > tesseract > any
        """
        priority = {
            "english": ["paddleocr_en", "tesseract_eng_ara", "tesseract"],
            "mixed":   ["paddleocr_en", "tesseract_eng_ara", "paddleocr_ar"],
            "arabic":  ["paddleocr_ar", "paddleocr_en", "tesseract_eng_ara"],
            "unknown": ["paddleocr_en", "tesseract_eng_ara", "paddleocr_ar"],
        }
        order = priority.get(language_hint, priority["unknown"])
        for name in order:
            eng = _GLOBAL_ENGINE_STORE.get(name)
            if eng and eng.available():
                return eng
        # Fallback: any available engine
        for eng in _GLOBAL_ENGINE_STORE.values():
            if eng.available():
                return eng
        return None
