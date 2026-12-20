import os, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

import pdfplumber

root = r"C:\Users\LENOVO\Desktop\00000"
# Only inspect the top-level PDFs and the subfolder PDFs
targets = []
for f in os.listdir(root):
    if f.lower().endswith(".pdf"):
        targets.append(os.path.join(root, f))

subfolder = None
for d in os.listdir(root):
    full = os.path.join(root, d)
    if os.path.isdir(full):
        for f in os.listdir(full):
            if f.lower().endswith(".pdf"):
                targets.append(os.path.join(full, f))
        subfolder = d

print(f"Found {len(targets)} PDFs")
print(f"Subfolder: {subfolder}")
print()

for path in targets:
    name = os.path.basename(path)
    try:
        with pdfplumber.open(path) as pdf:
            pages = len(pdf.pages)
            # sample first page
            p0 = pdf.pages[0]
            chars = len(p0.chars)
            text_sample = (p0.extract_text(x_tolerance=1) or "")[:120].replace("\n", " ")
            is_scan = chars < 5
            # detect Arabic
            import re
            ar = bool(re.search(r"[\u0600-\u06FF]", text_sample))
            en = bool(re.search(r"[A-Za-z]{3,}", text_sample))
            if ar and en: lang = "mixed"
            elif ar: lang = "arabic"
            elif en: lang = "english"
            else: lang = "unknown/scan"
            size_kb = round(os.path.getsize(path)/1024)
            print(f"{name:35s} pages={pages} scan={is_scan} lang={lang:8s} {size_kb:5d}KB  sample={text_sample[:80]!r}")
    except Exception as e:
        print(f"{name:35s} ERROR: {e}")