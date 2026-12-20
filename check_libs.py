import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
libs = [
    ("cv2", "opencv-python"),
    ("skimage", "scikit-image"),
    ("scipy", "scipy"),
    ("numpy", "numpy"),
    ("PIL", "Pillow"),
    ("pdfplumber", "pdfplumber"),
    ("paddleocr", "paddleocr"),
]
for mod, pkg in libs:
    try:
        m = __import__(mod)
        ver = getattr(m, "__version__", "?")
        print(f"  OK  {pkg:25s} ({ver})")
    except ImportError:
        print(f"  MISSING  {pkg}")