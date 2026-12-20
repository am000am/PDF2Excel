import sys, os, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
_ROOT = r"c:\Users\LENOVO\Desktop\PDF2Excel"
_PHASE3 = os.path.join(_ROOT, "phase3")
sys.path.insert(0, _PHASE3)

from pdf_processor import PdfProcessor

path = os.path.join(_ROOT, "benchmark", "invoices", "inv_02_arabic_scanned_A.pdf")
print(f"Testing inv_02 timing after rotation fix...")
t0 = time.time()
r = PdfProcessor(ocr_engine=None, image_output_dir=os.path.join(_PHASE3, "test_output", "timing_fix")).process(path)
dt = round(time.time()-t0, 2)
print(f"Time: {dt}s  pages={r.total_pages}  status={r.status.value}")
for p in r.pages:
    print(f"  p{p.page_number}: {p.page_type.value}  {p.processing_time_s}s  img={bool(p.image_path)}")