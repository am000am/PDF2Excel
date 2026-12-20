"""
Phase 3 — PaddleOCR engine adapter.

Wraps PaddleOCR through the OcrEngine interface.
Lazy-initialises the model on first use.
Does NOT import or modify any existing application file.
"""
from __future__ import annotations
import sys, os
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from pdf_processor.ocr_interface import OcrEngine, OcrPageResult, OcrWord, OcrEngineRegistry


class PaddleOcrEngine(OcrEngine):

    def __init__(self, lang: str = "en", use_gpu: bool = False):
        self._lang    = lang
        self._use_gpu = use_gpu
        self._ocr     = None   # lazy init

    @property
    def name(self) -> str:
        return f"paddleocr_{self._lang}"

    def available(self) -> bool:
        try:
            import paddleocr   # noqa: F401
            return True
        except ImportError:
            return False

    def _init(self):
        if self._ocr is None:
            from paddleocr import PaddleOCR
            self._ocr = PaddleOCR(
                use_angle_cls=False,
                lang=self._lang,
                use_gpu=self._use_gpu,
                show_log=False
            )
            # Warm up with a tiny image so the first real call returns results
            import numpy as np
            warm_img = np.ones((30, 100, 3), dtype=np.uint8) * 255
            try:
                self._ocr.ocr(warm_img, cls=False)
            except Exception:
                pass

    def process_image(self, img: Image.Image,
                      language_hint: str = "mixed") -> OcrPageResult:
        # Choose language based on hint if not explicitly overridden
        effective_lang = self._lang
        if language_hint == "arabic" and self._lang == "en":
            # Caller should have selected the Arabic engine; still run as configured
            pass

        try:
            self._init()
            img_w, img_h = img.size
            img_arr = np.array(img.convert("RGB"))
            result = self._ocr.ocr(img_arr, cls=False)
            words = []
            if result and result[0]:
                for line in result[0]:
                    if not line or len(line) < 2:
                        continue
                    bbox_pts = line[0]   # [[x0,y0],[x1,y0],[x1,y1],[x0,y1]]
                    txt_conf = line[1]
                    txt  = txt_conf[0] if isinstance(txt_conf,(list,tuple)) else str(txt_conf)
                    conf = float(txt_conf[1]) if isinstance(txt_conf,(list,tuple)) else 1.0
                    if not txt.strip():
                        continue
                    xs = [pt[0] for pt in bbox_pts]
                    ys = [pt[1] for pt in bbox_pts]
                    words.append(OcrWord(
                        text=txt.strip(),
                        x0=min(xs), y0=min(ys),
                        x1=max(xs), y1=max(ys),
                        confidence=max(0.0, min(1.0, conf))
                    ))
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


# Auto-register both language variants
OcrEngineRegistry.register(PaddleOcrEngine("en",  use_gpu=False))
OcrEngineRegistry.register(PaddleOcrEngine("ar",  use_gpu=False))
