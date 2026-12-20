import time, sys
t0 = time.time()
print("Starting...", flush=True)

import numpy as np
print(f"numpy OK ({time.time()-t0:.1f}s)", flush=True)

from PIL import Image, ImageDraw
print(f"PIL OK ({time.time()-t0:.1f}s)", flush=True)

print("Importing PaddleOCR...", flush=True)
from paddleocr import PaddleOCR
print(f"PaddleOCR imported ({time.time()-t0:.1f}s)", flush=True)

print("Initializing OCR (en)...", flush=True)
ocr = PaddleOCR(use_angle_cls=False, lang='en', use_gpu=False, show_log=False)
print(f"OCR initialized ({time.time()-t0:.1f}s)", flush=True)

img = Image.new("RGB", (400, 60), "white")
ImageDraw.Draw(img).text((10, 15), "Invoice No: INV-2024-00147  Total: 1725.00", fill="black")
result = ocr.ocr(np.array(img), cls=False)
print(f"Result ({time.time()-t0:.1f}s):", result)
