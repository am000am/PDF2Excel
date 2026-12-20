import sys, os, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
_ROOT = r"c:\Users\LENOVO\Desktop\PDF2Excel"
sys.path.insert(0, os.path.join(_ROOT, "phase3"))

# exactly like the test
from pdf_processor import PdfProcessor, PageType, DocStatus, Language

try:
    from pdf_processor.ocr_engines import tesseract_engine
    from pdf_processor.ocr_engines import paddleocr_engine
except Exception as e:
    print(f"Engine import error: {e}")

from pdf_processor.ocr_interface import OcrEngineRegistry
avail = OcrEngineRegistry.available_engines()
print(f"Available: {avail}")

import pdfplumber
path = os.path.join(_ROOT, "benchmark", "invoices", "inv_07_mixed_scanned.pdf")
proc = PdfProcessor(ocr_engine="auto", image_output_dir=os.path.join(_ROOT,"phase3","test_output","final_debug"))
result = proc.process(path)
pg = result.pages[0]
print(f"status={result.status.value}  page_type={pg.page_type.value}")
print(f"blocks={len(pg.text_blocks)}  full_text={len(pg.full_text)}")
print(f"error={pg.error}")
print(f"image_path={pg.image_path}")
print(f"image exists={os.path.exists(pg.image_path) if pg.image_path else False}")