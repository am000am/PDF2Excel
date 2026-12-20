import sys, os, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
_ROOT = r"c:\Users\LENOVO\Desktop\PDF2Excel"
sys.path.insert(0, os.path.join(_ROOT, "phase3"))

# Pre-warm PaddleOCR before processor runs
from pdf_processor.ocr_engines import paddleocr_engine
from pdf_processor.ocr_interface import OcrEngineRegistry
eng = OcrEngineRegistry.get("paddleocr_en")
print(f"Engine: {eng.name}  available: {eng.available()}")
# Force init
from PIL import Image
import numpy as np
warm = eng.process_image(Image.new("RGB",(100,30),"white"), "english")
print(f"Warm-up: {len(warm.words)} words")

# Now run processor with auto engine
from pdf_processor import PdfProcessor
path = os.path.join(_ROOT, "benchmark", "invoices", "inv_07_mixed_scanned.pdf")
t0 = time.time()
r = PdfProcessor(ocr_engine="auto", image_output_dir=os.path.join(_ROOT,"phase3","test_output","auto_test")).process(path)
dt = round(time.time()-t0, 2)
pg1 = r.pages[0]
print(f"Time: {dt}s  status={r.status.value}")
print(f"Page 1: type={pg1.page_type.value}  blocks={len(pg1.text_blocks)}  chars={len(pg1.full_text)}")
print(f"Sample text: {pg1.full_text[:200]}")
print(f"First 3 blocks:")
for b in pg1.text_blocks[:3]:
    print(f"  [{b.block_id}] conf={b.confidence:.2f} bbox={b.bbox.to_dict()} text={b.text[:50]!r}")