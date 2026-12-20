import sys, os, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
_ROOT = r"c:\Users\LENOVO\Desktop\PDF2Excel"
_PHASE3 = os.path.join(_ROOT, "phase3")
sys.path.insert(0, _PHASE3)
sys.path.insert(0, os.path.join(_PHASE3, "pdf_processor"))

# Simulate what the test does - import in test order
from pdf_processor import PdfProcessor, PageType, DocStatus, Language

# Then import engines as test does
try:
    from pdf_processor.ocr_engines import tesseract_engine
    from pdf_processor.ocr_engines import paddleocr_engine
except Exception as e:
    print(f"Engine import error: {e}")

from pdf_processor.ocr_interface import OcrEngineRegistry
avail = OcrEngineRegistry.available_engines()
print(f"Registry ID from pdf_processor: {id(OcrEngineRegistry._engines)}")
print(f"Available via pdf_processor path: {avail}")

# Now check what registry the processor uses
import pdf_processor.processor as proc_mod
print(f"Registry ID in processor module: {id(proc_mod.OcrEngineRegistry._engines)}")
print(f"Same? {id(OcrEngineRegistry._engines) == id(proc_mod.OcrEngineRegistry._engines)}")