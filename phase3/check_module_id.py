import sys, os, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
_ROOT = r"c:\Users\LENOVO\Desktop\PDF2Excel"
_PHASE3 = os.path.join(_ROOT, "phase3")
sys.path.insert(0, _PHASE3)
sys.path.insert(0, os.path.join(_PHASE3, "pdf_processor"))

# Check the problem - module identity
import pdf_processor.ocr_interface as iface1
import ocr_interface as iface2
print(f"Same module? {iface1 is iface2}")
print(f"iface1 registry id: {id(iface1.OcrEngineRegistry._engines)}")
print(f"iface2 registry id: {id(iface2.OcrEngineRegistry._engines)}")

# The engine registers into iface2 (direct import)
# but the test checks iface1 (package import)
# Fix: engines must import from the same path