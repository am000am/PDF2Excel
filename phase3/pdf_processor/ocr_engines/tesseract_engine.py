"""
Phase 3 — Tesseract OCR engine adapter.

Wraps the bundled Tesseract binary through the OcrEngine interface.
Does NOT import or modify the existing ocr.py in the application root.
"""
from __future__ import annotations
import os, sys, subprocess, tempfile, re
from PIL import Image, ImageOps

# Locate the tesseract bundle relative to the project root
_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))
_TESS_EXE  = os.path.join(_ROOT, "tesseract_bundle", "tesseract.exe")
_TESS_DATA = os.path.join(_ROOT, "tesseract_bundle", "tessdata")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from pdf_processor.ocr_interface import OcrEngine, OcrPageResult, OcrWord, OcrEngineRegistry


class TesseractEngine(OcrEngine):

    def __init__(self, lang: str = "eng+ara"):
        self._lang = lang
        os.environ.setdefault("TESSDATA_PREFIX", _TESS_DATA)

    @property
    def name(self) -> str:
        return f"tesseract_{self._lang.replace('+','_')}"

    def available(self) -> bool:
        return os.path.exists(_TESS_EXE)

    def _run(self, img_path: str, timeout: int = 180) -> str:
        env = {**os.environ, "TESSDATA_PREFIX": _TESS_DATA}
        kw = {}
        if os.name == "nt":
            kw["creationflags"] = 0x08000000  # no console window
        r = subprocess.run(
            [_TESS_EXE, img_path, "stdout",
             "-l", self._lang, "--psm", "6", "--oem", "1", "tsv"],
            capture_output=True, timeout=timeout, env=env, **kw
        )
        return r.stdout.decode("utf-8", "ignore")

    def _parse_tsv(self, tsv: str, img_w: int, img_h: int) -> list:
        words = []
        for line in tsv.split("\n")[1:]:
            parts = line.split("\t")
            if len(parts) < 12 or not parts[11].strip():
                continue
            try:
                conf = float(parts[10])
                x, y, w, h = int(parts[6]), int(parts[7]), int(parts[8]), int(parts[9])
            except (ValueError, IndexError):
                continue
            if conf < 0:
                continue
            words.append(OcrWord(
                text=parts[11].strip(),
                x0=float(x), y0=float(y),
                x1=float(x + w), y1=float(y + h),
                confidence=max(0.0, min(1.0, conf / 100.0))
            ))
        return words

    def process_image(self, img: Image.Image,
                      language_hint: str = "mixed") -> OcrPageResult:
        try:
            img_w, img_h = img.size
            gray = ImageOps.autocontrast(img.convert("L"), cutoff=1)
            with tempfile.TemporaryDirectory() as d:
                p = os.path.join(d, "page.png")
                gray.save(p)
                tsv = self._run(p)
            words = self._parse_tsv(tsv, img_w, img_h)
            return OcrPageResult(
                engine_name=self.name,
                words=words,
                image_width=img_w,
                image_height=img_h,
            )
        except Exception as e:
            return OcrPageResult(
                engine_name=self.name, words=[],
                image_width=getattr(img, "width", 0),
                image_height=getattr(img, "height", 0),
                error=str(e)
            )


# Auto-register
OcrEngineRegistry.register(TesseractEngine("eng+ara"))
