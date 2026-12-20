import os, sys, io, subprocess, tempfile
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
import pdfplumber

TESS = r"C:\Users\LENOVO\Desktop\PDF2Excel\tesseract_bundle\tesseract.exe"
os.environ["TESSDATA_PREFIX"] = r"C:\Users\LENOVO\Desktop\PDF2Excel\tesseract_bundle\tessdata"

samples = [
    r"C:\Users\LENOVO\Desktop\00000\السيف 09.12.2026\26000018.pdf",
    r"C:\Users\LENOVO\Desktop\00000\السيف 09.12.2026\26000082.pdf",
    r"C:\Users\LENOVO\Desktop\00000\السيف 09.12.2026\SAIFM12601063.pdf",
    r"C:\Users\LENOVO\Desktop\00000\السيف 09.12.2026\كشف الفواتير.pdf",
    r"C:\Users\LENOVO\Desktop\00000\00.pdf",
    r"C:\Users\LENOVO\Desktop\00000\01.pdf",
]

for path in samples:
    name = os.path.basename(path)
    if not os.path.exists(path):
        print(f"{name}: FILE NOT FOUND")
        continue
    print(f"\n{'='*55}")
    print(f"File: {name}  ({round(os.path.getsize(path)/1024)}KB)")
    try:
        with pdfplumber.open(path) as pdf:
            pages = len(pdf.pages)
            print(f"Pages: {pages}")
            # render page 0 and OCR first 300 chars
            img = pdf.pages[0].to_image(resolution=150).original.convert("RGB")
        with tempfile.TemporaryDirectory() as d:
            imgp = os.path.join(d, "p.png")
            img.save(imgp)
            r = subprocess.run(
                [TESS, imgp, "stdout", "-l", "eng+ara", "--psm", "6"],
                capture_output=True, timeout=60
            )
            text = r.stdout.decode("utf-8", "ignore")[:600].strip()
            print(f"OCR preview (first 600 chars):\n{text}")
    except Exception as e:
        print(f"ERROR: {e}")