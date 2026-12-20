import os, sys, io, subprocess, tempfile
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
import pdfplumber

TESS = r"C:\Users\LENOVO\Desktop\PDF2Excel\tesseract_bundle\tesseract.exe"
os.environ["TESSDATA_PREFIX"] = r"C:\Users\LENOVO\Desktop\PDF2Excel\tesseract_bundle\tessdata"

# Test two invoices at 200 DPI 
samples = [
    r"C:\Users\LENOVO\Desktop\00000\السيف 09.12.2026\26000082.pdf",
    r"C:\Users\LENOVO\Desktop\00000\السيف 09.12.2026\26000018.pdf",
]

for path in samples:
    name = os.path.basename(path)
    print(f"\n{'='*55}\n{name}\n{'='*55}")
    with pdfplumber.open(path) as pdf:
        # First page at 200 DPI
        img = pdf.pages[0].to_image(resolution=200).original.convert("RGB")
    with tempfile.TemporaryDirectory() as d:
        imgp = os.path.join(d, "p.png")
        img.save(imgp)
        r = subprocess.run(
            [TESS, imgp, "stdout", "-l", "eng+ara", "--psm", "6", "--oem", "1"],
            capture_output=True, timeout=120
        )
        text = r.stdout.decode("utf-8", "ignore").strip()
        print(text[:1500])