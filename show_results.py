import os, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

res = r"c:\Users\LENOVO\Desktop\PDF2Excel\benchmark\results"

# Show all three engine outputs for each invoice side-by-side
invoices = [
    "inv_01_mixed_summary",
    "inv_02_arabic_scanned_A",
    "inv_07_mixed_scanned",
]

for inv in invoices:
    print(f"\n{'='*60}")
    print(f"INVOICE: {inv}")
    print(f"{'='*60}")
    for eng in ["tesseract","paddleocr_en","paddleocr_ar"]:
        fname = f"{inv}_p01_{eng}.txt"
        fpath = os.path.join(res, fname)
        if os.path.exists(fpath):
            txt = open(fpath, encoding="utf-8").read().strip()
            print(f"\n--- {eng} ({len(txt)} chars) ---")
            print(txt[:800])
        else:
            print(f"\n--- {eng}: NOT FOUND ---")