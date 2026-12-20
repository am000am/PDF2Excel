import sys, os, io, logging
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
logging.basicConfig(level=logging.DEBUG, stream=sys.stdout, format="%(name)s: %(message)s")

_ROOT = r"c:\Users\LENOVO\Desktop\PDF2Excel"
sys.path.insert(0, os.path.join(_ROOT, "phase3"))

from pdf_processor import PdfProcessor, PageType
from pdf_processor.ocr_engines import tesseract_engine, paddleocr_engine
from pdf_processor.ocr_interface import OcrEngineRegistry

avail = OcrEngineRegistry.available_engines()
print(f"Available: {avail}")

# Manually test the engine resolution 
eng = OcrEngineRegistry.best_for("mixed")
print(f"Best engine for mixed: {eng}")

# Test OCR directly via the resolved engine
import pdfplumber
from PIL import Image
path = os.path.join(_ROOT, "benchmark", "invoices", "inv_07_mixed_scanned.pdf")
with pdfplumber.open(path) as pdf:
    img = pdf.pages[0].to_image(resolution=200).original.convert("RGB")
print(f"Image: {img.size}")

ocr_result = eng.process_image(img, "mixed")
print(f"OCR words: {len(ocr_result.words)}  error: {ocr_result.error}")
if ocr_result.words:
    print(f"First word: {ocr_result.words[0]}")