import os, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
import pdfplumber

# Check 0000.pdf - digital English
path = r"C:\Users\LENOVO\Desktop\00000\0000.pdf"
print(f"=== {os.path.basename(path)} ===")
with pdfplumber.open(path) as pdf:
    print(f"Pages: {len(pdf.pages)}")
    for i, pg in enumerate(pdf.pages[:3]):
        txt = pg.extract_text(x_tolerance=1) or ""
        print(f"Page {i+1} ({len(pg.chars)} chars):\n{txt[:400]}\n")