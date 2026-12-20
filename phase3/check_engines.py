import sys, os, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
_ROOT = r"c:\Users\LENOVO\Desktop\PDF2Excel"
_PHASE3 = os.path.join(_ROOT, "phase3")
sys.path.insert(0, _PHASE3)
sys.path.insert(0, os.path.join(_PHASE3, "pdf_processor"))

# Import engines explicitly to trigger registration
from pdf_processor.ocr_engines import tesseract_engine
from pdf_processor.ocr_engines import paddleocr_engine
from pdf_processor.ocr_interface import OcrEngineRegistry

avail = OcrEngineRegistry.available_engines()
print(f"Available engines after import: {avail}")

# Check tesseract path
import pdf_processor.ocr_engines.tesseract_engine as te
print(f"Tesseract exe: {te._TESS_EXE}")
print(f"Tesseract exists: {os.path.exists(te._TESS_EXE)}")