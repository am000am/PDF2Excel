import sys, os, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
_ROOT = r"c:\Users\LENOVO\Desktop\PDF2Excel"
sys.path.insert(0, os.path.join(_ROOT, "phase3"))

import pdfplumber
from pdf_processor.ocr_engines import paddleocr_engine
from pdf_processor.ocr_interface import OcrEngineRegistry
from PIL import Image
import numpy as np

eng = OcrEngineRegistry.get("paddleocr_en")
print(f"Engine available: {eng.available()}")

# Load the page image directly
path = os.path.join(_ROOT, "benchmark", "invoices", "inv_07_mixed_scanned.pdf")
with pdfplumber.open(path) as pdf:
    img = pdf.pages[0].to_image(resolution=200).original.convert("RGB")
print(f"Image: {img.size}")

result = eng.process_image(img, "mixed")
print(f"OCR result: words={len(result.words)}  error={result.error}")
print(f"Full text: {result.full_text[:200]!r}")
if result.words:
    for w in result.words[:5]:
        print(f"  word: {w.text!r} conf={w.confidence:.2f} bbox=({w.x0:.0f},{w.y0:.0f},{w.x1:.0f},{w.y1:.0f})")