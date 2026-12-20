import os, sys, io, subprocess, tempfile
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
import pdfplumber

TESS = r"C:\Users\LENOVO\Desktop\PDF2Excel\tesseract_bundle\tesseract.exe"
os.environ["TESSDATA_PREFIX"] = r"C:\Users\LENOVO\Desktop\PDF2Excel\tesseract_bundle\tessdata"

samples = [
    r"C:\Users\LENOVO\Desktop\00000\السيف 09.12.2026\كشف الفواتير.pdf",
    r"C:\Users\LENOVO\Desktop\00000\السيف 09.12.2026\SAIFM12601063.pdf",
    r"C:\Users\LENOVO\Desktop\00000\السيف 09.12.2026\26000082.pdf",
]

for path in samples:
    name = os.path.basename(path)
    print(f"\n{'='*55}\n{name}\n{'='*55}")
    with pdfplumber.open(path) as pdf:
        pages = len(pdf.pages)
        print(f"Pages: {pages}")
        # Try page 0 at 300 DPI for best quality
        img = pdf.pages[0].to_image(resolution=300).original.convert("RGB")
        print(f"Image size: {img.size}")
    with tempfile.TemporaryDirectory() as d:
        imgp = os.path.join(d, "p.png")
        img.save(imgp)
        # Try Arabic-only first
        r = subprocess.run(
            [TESS, imgp, "stdout", "-l", "ara", "--psm", "6", "--oem", "1"],
            capture_output=True, timeout=120
        )
        text = r.stdout.decode("utf-8", "ignore").strip()
        print(f"Arabic-only OCR (first 800 chars):\n{text[:800]}")