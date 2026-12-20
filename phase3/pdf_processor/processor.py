"""
Phase 3 — PDF Processor core.

Entry point: PdfProcessor.process(path) → DocumentResult

Design:
  - Page-level detection (digital vs scanned vs mixed vs empty)
  - OCR engine is injected, not hardcoded
  - Errors on individual pages are isolated
  - All source coordinates and IDs are preserved
  - No dependency on existing application modules
"""
from __future__ import annotations

import os, sys, re, io, time, logging
from typing import Optional, Callable
from pathlib import Path

import pdfplumber
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pdf_processor.schema import (
    PageResult, DocumentResult, TextBlock, BBox,
    PageType, DocStatus, Language,
    make_doc_id, make_block_id,
)
from pdf_processor.ocr_interface import OcrEngine, OcrEngineRegistry

logger = logging.getLogger(__name__)


# ── Language detection ────────────────────────────────────────────────────────

_AR_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")
_EN_RE = re.compile(r"[A-Za-z]{2,}")

def detect_language(text: str) -> Language:
    if not text or not text.strip():
        return Language.UNKNOWN
    has_ar = bool(_AR_RE.search(text))
    has_en = bool(_EN_RE.search(text))
    if has_ar and has_en:
        return Language.MIXED
    if has_ar:
        return Language.ARABIC
    if has_en:
        return Language.ENGLISH
    return Language.UNKNOWN


# ── Digital text extraction ───────────────────────────────────────────────────

_DIGITAL_CHAR_THRESHOLD = 5   # fewer chars → treat as scan


def _extract_digital(page, doc_id: str, page_num: int) -> tuple[str, list]:
    """
    Extract text and word-level bounding boxes from a pdfplumber page.
    Returns (full_text, list[TextBlock]).
    """
    W, H = float(page.width), float(page.height)
    full_text = page.extract_text(x_tolerance=1) or ""
    # Arabic visual-order fix (mirrors engine.fix_arabic logic, standalone)
    full_text = _fix_arabic(full_text)

    blocks = []
    try:
        words = page.extract_words(x_tolerance=3, y_tolerance=3,
                                    keep_blank_chars=False) or []
    except Exception:
        words = []

    for idx, w in enumerate(words):
        raw_text = w.get("text", "").replace("\x00", "").strip()
        if not raw_text:
            continue
        try:
            bbox = BBox.from_pixels(
                float(w["x0"]), float(w["top"]),
                float(w["x1"]), float(w["bottom"]),
                W, H
            )
        except (KeyError, ValueError, ZeroDivisionError):
            continue
        lang = detect_language(raw_text)
        blocks.append(TextBlock(
            block_id=make_block_id(doc_id, page_num, idx),
            text=raw_text,
            bbox=bbox,
            confidence=1.0,
            source="pdfplumber",
            language=lang,
        ))

    return full_text.strip(), blocks


def _fix_arabic(text: str) -> str:
    """
    Minimal Arabic visual-order fix for display purposes.
    Does not depend on engine.py.
    """
    if not text or not _AR_RE.search(text):
        return text
    import unicodedata
    lines_out = []
    for line in text.split("\n"):
        if not _AR_RE.search(line):
            lines_out.append(line); continue
        line = unicodedata.normalize("NFKC", line.replace("\x00", ""))
        toks = line.split(" ")
        res, run = [], []
        for t in toks:
            if _AR_RE.search(t):
                run.append(t)
            else:
                if run:
                    res.extend(reversed(run)); run = []
                res.append(t)
        if run:
            res.extend(reversed(run))
        lines_out.append(" ".join(res))
    return "\n".join(lines_out)


# ── Rotation detection ────────────────────────────────────────────────────────

def _detect_rotation(img: Image.Image) -> int:
    """
    Detect page rotation using Tesseract's OSD mode if available.
    Returns degrees clockwise to rotate to correct orientation (0 / 90 / 180 / 270).
    Falls back to 0 if OSD fails.
    """
    _HERE = os.path.dirname(os.path.abspath(__file__))
    _ROOT = os.path.dirname(os.path.dirname(_HERE))
    tess = os.path.join(_ROOT, "tesseract_bundle", "tesseract.exe")
    tdata = os.path.join(_ROOT, "tesseract_bundle", "tessdata")
    if not os.path.exists(tess):
        return 0
    import subprocess, tempfile
    env = {**os.environ, "TESSDATA_PREFIX": tdata}
    small = img.copy()
    small.thumbnail((1200, 1200))
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "t.png")
        small.save(p)
        try:
            kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
            r = subprocess.run([tess, p, "stdout", "--psm", "0"],
                               capture_output=True, timeout=15, env=env, **kw)
            out = r.stdout.decode("utf-8","ignore") + r.stderr.decode("utf-8","ignore")
        except Exception:
            return 0
    # Only use OSD result — do not fall back to the 4-rotation brute-force scan
    # (that is too slow for the processor; keep this function fast)
    m = re.search(r"Rotate:\s*(\d+)", out)
    c = re.search(r"Orientation confidence:\s*([\d.]+)", out)
    if m and c and float(c.group(1)) >= 2.0:
        return int(m.group(1)) % 360
    return 0


# ── Page classifier ───────────────────────────────────────────────────────────

def _classify_page(plumber_page) -> PageType:
    n_chars = len(plumber_page.chars)
    n_images = len(plumber_page.images) if hasattr(plumber_page, "images") else 0
    if n_chars >= _DIGITAL_CHAR_THRESHOLD and n_images > 0:
        return PageType.MIXED
    if n_chars >= _DIGITAL_CHAR_THRESHOLD:
        return PageType.DIGITAL
    if n_images > 0 or n_chars == 0:
        return PageType.SCANNED
    return PageType.EMPTY


# ── Main processor ────────────────────────────────────────────────────────────

class PdfProcessor:
    """
    Converts a PDF file into a DocumentResult containing structured page data.

    Usage:
        proc = PdfProcessor()
        result = proc.process("/path/to/invoice.pdf")

    The processor is OCR-engine-agnostic.
    Pass ocr_engine=None to skip OCR on scanned pages (images still rendered).
    Pass ocr_engine="auto" to auto-select from the registry.
    Pass a concrete OcrEngine instance for explicit control.
    """

    # DPI for rendering scanned pages
    RENDER_DPI: int = 200

    def __init__(
        self,
        ocr_engine = "auto",
        image_output_dir: Optional[str] = None,
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
        keep_images: bool = True,
    ):
        """
        ocr_engine:
            None           — skip OCR (images saved, no text from scanned pages)
            "auto"         — select best available engine per page
            OcrEngine      — use this engine for all scanned pages
        image_output_dir:
            Directory to save rendered page images.
            If None, a temp-like subdir under the output is used.
        progress_callback:
            Called as callback(current_page, total_pages, message).
        keep_images:
            If False, rendered images are deleted after the DocumentResult is built.
        """
        self._ocr_arg        = ocr_engine
        self._image_dir      = image_output_dir
        self._progress       = progress_callback or (lambda *a: None)
        self._keep_images    = keep_images

    # ── Public API ─────────────────────────────────────────────────────────────

    def process(self, pdf_path: str) -> DocumentResult:
        """
        Process one PDF file. Never raises — errors go into DocumentResult.
        """
        t_start = time.time()
        pdf_path = str(Path(pdf_path).resolve())

        if not os.path.exists(pdf_path):
            return DocumentResult(
                doc_id="unknown", source_path=pdf_path,
                filename=os.path.basename(pdf_path),
                file_hash="", total_pages=0,
                status=DocStatus.ERROR,
                error=f"File not found: {pdf_path}",
                created_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )

        # Stable document ID
        try:
            doc_id, file_hash = make_doc_id(pdf_path)
        except Exception as e:
            doc_id, file_hash = "err000", ""

        filename = os.path.basename(pdf_path)

        # Image output directory
        img_dir = self._image_dir
        if img_dir is None:
            img_dir = os.path.join(
                os.path.dirname(pdf_path), f".pdf_processor_images_{doc_id}"
            )
        os.makedirs(img_dir, exist_ok=True)

        # Open PDF
        try:
            pdf = pdfplumber.open(pdf_path)
        except Exception as e:
            err = str(e)
            if "password" in err.lower() or "encrypted" in err.lower():
                err = f"Password-protected PDF: {err}"
            return DocumentResult(
                doc_id=doc_id, source_path=pdf_path, filename=filename,
                file_hash=file_hash, total_pages=0,
                status=DocStatus.ERROR, error=err,
                created_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )

        total_pages = len(pdf.pages)
        doc = DocumentResult(
            doc_id=doc_id, source_path=pdf_path, filename=filename,
            file_hash=file_hash, total_pages=total_pages,
            created_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
        )

        failed_pages = 0
        for pg_idx in range(total_pages):
            pg_num = pg_idx + 1
            self._progress(pg_num, total_pages, f"Processing page {pg_num}/{total_pages}")
            page_result = self._process_page(
                pdf, pg_idx, pg_num, doc_id, img_dir, pdf_path
            )
            doc.pages.append(page_result)
            if page_result.status != "ok":
                failed_pages += 1
                logger.warning("Page %d of %s: %s", pg_num, filename, page_result.error)

        pdf.close()

        if failed_pages == total_pages:
            doc.status = DocStatus.ERROR
            doc.error  = f"All {total_pages} pages failed to process."
        elif failed_pages > 0:
            doc.status = DocStatus.PARTIAL
            doc.error  = f"{failed_pages}/{total_pages} pages had errors."
        else:
            doc.status = DocStatus.OK

        # Clean up images if not keeping them
        if not self._keep_images:
            for pg in doc.pages:
                if pg.image_path and os.path.exists(pg.image_path):
                    try: os.remove(pg.image_path)
                    except Exception: pass

        doc.processing_time_s = round(time.time() - t_start, 3)
        self._progress(total_pages, total_pages, "Done")
        return doc

    # ── Internal helpers ───────────────────────────────────────────────────────

    def _process_page(
        self, pdf, pg_idx: int, pg_num: int,
        doc_id: str, img_dir: str, pdf_path: str
    ) -> PageResult:
        t0 = time.time()
        try:
            plumber_page = pdf.pages[pg_idx]
        except Exception as e:
            return PageResult(
                doc_id=doc_id, page_number=pg_num,
                page_type=PageType.ERROR, language=Language.UNKNOWN,
                width_pt=0, height_pt=0,
                status="error", error=f"Could not access page: {e}",
                processing_time_s=round(time.time()-t0, 3),
            )

        W = float(plumber_page.width)
        H = float(plumber_page.height)
        page_type = _classify_page(plumber_page)

        result = PageResult(
            doc_id=doc_id, page_number=pg_num,
            page_type=page_type, language=Language.UNKNOWN,
            width_pt=W, height_pt=H,
        )

        # ── Digital path ───────────────────────────────────────────────────────
        if page_type in (PageType.DIGITAL, PageType.MIXED):
            try:
                full_text, blocks = _extract_digital(plumber_page, doc_id, pg_num)
                result.full_text   = full_text
                result.text_blocks = blocks
                result.language    = detect_language(full_text)
            except Exception as e:
                result.status = "error"
                result.error  = f"Digital extraction failed: {e}"

        # ── Scanned / Mixed path — render image ────────────────────────────────
        if page_type in (PageType.SCANNED, PageType.MIXED):
            img_result = self._render_and_ocr(
                plumber_page, pg_idx, pg_num, doc_id, img_dir, pdf_path, result
            )
            if img_result:
                result.image_path, result.image_width_px, \
                    result.image_height_px, result.rotation_deg = img_result

        # ── Empty page ─────────────────────────────────────────────────────────
        if page_type == PageType.EMPTY:
            result.full_text = ""
            result.language  = Language.UNKNOWN

        if result.language == Language.UNKNOWN and result.full_text:
            result.language = detect_language(result.full_text)

        result.processing_time_s = round(time.time() - t0, 3)
        return result

    def _render_and_ocr(
        self, plumber_page, pg_idx: int, pg_num: int,
        doc_id: str, img_dir: str, pdf_path: str,
        result: PageResult
    ) -> Optional[tuple]:
        """
        Render the page to an image, detect rotation, optionally run OCR.
        Returns (image_path, width_px, height_px, rotation_deg) or None on error.
        """
        # Render
        try:
            img = plumber_page.to_image(resolution=self.RENDER_DPI).original.convert("RGB")
        except Exception as e:
            result.status = "error"
            result.error  = (result.error or "") + f" | Render failed: {e}"
            return None

        # Rotation detection
        rotation = 0
        try:
            rotation = _detect_rotation(img)
            if rotation:
                img = img.rotate(-rotation, expand=True)
                logger.debug("Page %d: rotated %d°", pg_num, rotation)
        except Exception as e:
            logger.debug("Rotation detection failed on page %d: %s", pg_num, e)

        # Save image
        img_filename = f"{doc_id}_p{pg_num:03d}.png"
        img_path = os.path.join(img_dir, img_filename)
        try:
            img.save(img_path)
        except Exception as e:
            result.error = (result.error or "") + f" | Image save failed: {e}"
            img_path = None

        W_px, H_px = img.size

        # OCR
        ocr_engine = self._resolve_engine(result.language)
        if ocr_engine is not None:
            try:
                lang_hint = result.language.value if result.language != Language.UNKNOWN else "mixed"
                ocr_result = ocr_engine.process_image(img, language_hint=lang_hint)
                if ocr_result.error:
                    result.error = (result.error or "") + f" | OCR error: {ocr_result.error}"
                else:
                    # Convert OCR words → TextBlocks
                    existing_count = len(result.text_blocks)
                    for idx, w in enumerate(ocr_result.words):
                        if not w.text.strip():
                            continue
                        bbox = BBox.from_pixels(w.x0, w.y0, w.x1, w.y1, W_px, H_px)
                        lang = detect_language(w.text)
                        result.text_blocks.append(TextBlock(
                            block_id=make_block_id(doc_id, pg_num, existing_count + idx),
                            text=w.text,
                            bbox=bbox,
                            confidence=w.confidence,
                            source=ocr_engine.name,
                            language=lang,
                        ))
                    # Build full text from OCR words
                    if ocr_result.words and not result.full_text:
                        result.full_text = ocr_result.full_text
                        result.language  = detect_language(result.full_text)
            except Exception as e:
                result.error = (result.error or "") + f" | OCR exception: {e}"

        return img_path, W_px, H_px, rotation

    def _resolve_engine(self, language: Language) -> Optional[OcrEngine]:
        """Return the OCR engine to use, respecting the constructor argument."""
        if self._ocr_arg is None:
            return None
        if self._ocr_arg == "auto":
            # Ensure engines are registered by importing them
            try:
                import importlib
                import sys as _sys
                _phase3 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                if _phase3 not in _sys.path:
                    _sys.path.insert(0, _phase3)
                importlib.import_module("pdf_processor.ocr_engines.tesseract_engine")
                importlib.import_module("pdf_processor.ocr_engines.paddleocr_engine")
            except Exception:
                pass
            hint = language.value if language != Language.UNKNOWN else "mixed"
            return OcrEngineRegistry.best_for(hint)
        if isinstance(self._ocr_arg, OcrEngine):
            return self._ocr_arg if self._ocr_arg.available() else None
        # String name lookup
        if isinstance(self._ocr_arg, str):
            eng = OcrEngineRegistry.get(self._ocr_arg)
            return eng if (eng and eng.available()) else None
        return None
