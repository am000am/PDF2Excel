import os, sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
import pdfplumber, numpy as np

samples = [
    r"C:\Users\LENOVO\Desktop\00000\السيف 09.12.2026\كشف الفواتير.pdf",
    r"C:\Users\LENOVO\Desktop\00000\السيف 09.12.2026\26000082.pdf",
]

from paddleocr import PaddleOCR
print("Initializing PaddleOCR (Arabic)...", flush=True)
ocr_ar = PaddleOCR(use_angle_cls=False, lang="ar", use_gpu=False, show_log=False)
print("Initializing PaddleOCR (English)...", flush=True)
ocr_en = PaddleOCR(use_angle_cls=False, lang="en", use_gpu=False, show_log=False)
print("Ready\n", flush=True)

for path in samples:
    name = os.path.basename(path)
    print(f"\n{'='*55}\n{name}\n{'='*55}")
    with pdfplumber.open(path) as pdf:
        img = pdf.pages[0].to_image(resolution=200).original.convert("RGB")
    img_arr = np.array(img)
    
    t0 = time.time()
    result = ocr_ar.ocr(img_arr, cls=False)
    dt = round(time.time()-t0, 1)
    print(f"Arabic model ({dt}s):")
    if result and result[0]:
        for line in result[0][:20]:
            if line and len(line)>=2:
                txt = line[1][0] if isinstance(line[1],(list,tuple)) else str(line[1])
                conf = round(float(line[1][1]),3) if isinstance(line[1],(list,tuple)) else 0
                print(f"  [{conf}] {txt}")
    
    t0 = time.time()
    result2 = ocr_en.ocr(img_arr, cls=False)
    dt2 = round(time.time()-t0, 1)
    print(f"English model ({dt2}s):")
    if result2 and result2[0]:
        for line in result2[0][:20]:
            if line and len(line)>=2:
                txt = line[1][0] if isinstance(line[1],(list,tuple)) else str(line[1])
                conf = round(float(line[1][1]),3) if isinstance(line[1],(list,tuple)) else 0
                print(f"  [{conf}] {txt}")