import os, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
import pdfplumber

downloads = r"C:\Users\LENOVO\Downloads"
pdfs = [f for f in os.listdir(downloads) if f.lower().endswith(".pdf")]
print(f"Found {len(pdfs)} PDFs in Downloads\n")

for name in sorted(pdfs):
    path = os.path.join(downloads, name)
    try:
        with pdfplumber.open(path) as pdf:
            pages = len(pdf.pages)
            p0 = pdf.pages[0]
            chars = len(p0.chars)
            txt = (p0.extract_text(x_tolerance=1) or "")[:200].replace("\n"," ")
            is_scan = chars < 5
            import re
            ar = bool(re.search(r"[\u0600-\u06FF]", txt))
            en = bool(re.search(r"[A-Za-z]{3,}", txt))
            if ar and en: lang = "mixed"
            elif ar: lang = "arabic"
            elif en: lang = "english"
            else: lang = "scan"
            size = round(os.path.getsize(path)/1024)
            print(f"{name[:50]:50s} p={pages} scan={is_scan} {lang:8s} {size:5d}KB")
            if txt.strip(): print(f"  sample: {txt[:120]}")
    except Exception as e:
        print(f"{name[:50]:50s} ERROR: {e}")