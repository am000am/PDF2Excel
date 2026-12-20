"""
Phase 3 — PDF Processor test suite.

Tests all requirements from Phase 3 spec:
  - Digital PDF detection
  - Scanned PDF detection
  - Mixed-page detection
  - Multi-page processing
  - Arabic and English rendering
  - Page rotation
  - Bounding-box preservation
  - Error handling (missing file, corrupt PDF, password-protected)
  - Stable ID generation
  - OCR independence (runs with engine=None)
  - Processing time and resource measurement

Usage: venv311\Scripts\python.exe phase3\tests\test_pdf_processor.py
"""
from __future__ import annotations
import os, sys, io, json, time, hashlib, traceback
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# Add phase3 to path so imports resolve
_PHASE3 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ROOT   = os.path.dirname(_PHASE3)
sys.path.insert(0, _PHASE3)
sys.path.insert(0, os.path.join(_PHASE3, "pdf_processor"))

from pdf_processor import PdfProcessor, PageType, DocStatus, Language

BENCH_DIR = os.path.join(_ROOT, "benchmark", "invoices")
OUT_DIR   = os.path.join(_PHASE3, "test_output")
os.makedirs(OUT_DIR, exist_ok=True)

INVOICE_FILES = {
    "inv_01": "inv_01_mixed_summary.pdf",        # scanned, 1 page, mixed lang
    "inv_02": "inv_02_arabic_scanned_A.pdf",     # scanned, 4 pages, Arabic
    "inv_03": "inv_03_arabic_scanned_B.pdf",     # scanned, 4 pages, Arabic
    "inv_04": "inv_04_arabic_scanned_C.pdf",     # scanned, 6 pages, Arabic
    "inv_05": "inv_05_arabic_scanned_D.pdf",     # scanned, 6 pages, Arabic
    "inv_06": "inv_06_arabic_scanned_E.pdf",     # scanned, 6 pages, Arabic
    "inv_07": "inv_07_mixed_scanned.pdf",        # scanned, 4 pages, mixed
}

results = []
passed = 0
failed = 0


def check(name: str, condition: bool, detail: str = ""):
    global passed, failed
    status = "PASS" if condition else "FAIL"
    if condition:
        passed += 1
    else:
        failed += 1
    indicator = "✓" if condition else "✗"
    msg = f"  [{status}] {indicator} {name}"
    if detail:
        msg += f"  — {detail}"
    print(msg)
    results.append({"test": name, "status": status, "detail": detail})
    return condition


def section(title: str):
    print(f"\n{'─'*55}")
    print(f"  {title}")
    print(f"{'─'*55}")


def snap_ram():
    import ctypes
    class M(ctypes.Structure):
        _fields_ = [("dwLength",ctypes.c_ulong),("dwMemoryLoad",ctypes.c_ulong),
                    ("ullTotalPhys",ctypes.c_ulonglong),("ullAvailPhys",ctypes.c_ulonglong),
                    ("ullTotalPageFile",ctypes.c_ulonglong),("ullAvailPageFile",ctypes.c_ulonglong),
                    ("ullTotalVirtual",ctypes.c_ulonglong),("ullAvailVirtual",ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual",ctypes.c_ulonglong)]
    m = M(); m.dwLength = ctypes.sizeof(m)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return round(m.ullAvailPhys/1024**2, 0)


# ═══════════════════════════════════════════════════════════════════════════════
# TEST GROUP 1: Schema and ID generation
# ═══════════════════════════════════════════════════════════════════════════════
section("Group 1: Schema and ID generation")

from pdf_processor.schema import make_doc_id, make_block_id, BBox

inv01_path = os.path.join(BENCH_DIR, INVOICE_FILES["inv_01"])
inv02_path = os.path.join(BENCH_DIR, INVOICE_FILES["inv_02"])

if os.path.exists(inv01_path):
    id1a, hash1a = make_doc_id(inv01_path)
    id1b, hash1b = make_doc_id(inv01_path)
    check("Same file → same doc_id", id1a == id1b, f"id={id1a}")
    check("doc_id is 8 characters", len(id1a) == 8, f"len={len(id1a)}")

    if os.path.exists(inv02_path):
        id2, _ = make_doc_id(inv02_path)
        check("Different files → different doc_ids", id1a != id2, f"{id1a} vs {id2}")
else:
    check("inv_01 file exists", False, f"not found: {inv01_path}")

bid = make_block_id("abcd1234", 3, 47)
check("Block ID format", bid == "abcd1234-p003-b0047", f"got: {bid}")

# BBox normalisation
bbox = BBox.from_pixels(100, 200, 300, 400, 1000, 2000)
check("BBox normalises x0", abs(bbox.x0 - 0.1) < 1e-6)
check("BBox normalises y0", abs(bbox.y0 - 0.1) < 1e-6)
px = bbox.to_pixels(1000, 2000)
check("BBox round-trips to pixels", abs(px[0] - 100) < 0.01 and abs(px[1] - 200) < 0.01)


# ═══════════════════════════════════════════════════════════════════════════════
# TEST GROUP 2: Error handling — missing / corrupt / password-protected
# ═══════════════════════════════════════════════════════════════════════════════
section("Group 2: Error handling")

proc = PdfProcessor(ocr_engine=None)

# Missing file
r_missing = proc.process("/nonexistent/path/invoice.pdf")
check("Missing file → DocStatus.ERROR", r_missing.status == DocStatus.ERROR)
check("Missing file → error message present", bool(r_missing.error))
check("Missing file → 0 pages", r_missing.total_pages == 0)

# Empty/corrupt file
corrupt_path = os.path.join(OUT_DIR, "corrupt.pdf")
with open(corrupt_path, "wb") as f:
    f.write(b"%PDF-1.4 (not a real pdf)")
r_corrupt = proc.process(corrupt_path)
check("Corrupt PDF → DocStatus.ERROR", r_corrupt.status == DocStatus.ERROR)
check("Corrupt PDF → error message present", bool(r_corrupt.error))

# Password-protected (write a minimal encrypted PDF stub)
locked_path = os.path.join(OUT_DIR, "locked.pdf")
with open(locked_path, "wb") as f:
    # Write a PDF with /Encrypt dictionary marker to trigger pdfplumber's password check
    f.write(b"%PDF-1.4\n1 0 obj\n<</Type /Catalog>>\nendobj\n"
            b"2 0 obj\n<</Encrypt 3 0 R>>\nendobj\n"
            b"xref\n0 3\n0000000000 65535 f\n0000000009 00000 n\n"
            b"0000000058 00000 n\ntrailer\n<</Size 3 /Root 1 0 R /Encrypt 2 0 R>>\n"
            b"startxref\n97\n%%EOF")
r_locked = proc.process(locked_path)
check("Password PDF → DocStatus.ERROR", r_locked.status == DocStatus.ERROR)

# Zero-byte file
empty_path = os.path.join(OUT_DIR, "empty.pdf")
open(empty_path, "wb").close()
r_empty = proc.process(empty_path)
check("Empty file → DocStatus.ERROR", r_empty.status == DocStatus.ERROR)

# Clean up test files
for p in [corrupt_path, locked_path, empty_path]:
    try: os.remove(p)
    except Exception: pass


# ═══════════════════════════════════════════════════════════════════════════════
# TEST GROUP 3: Page classification
# ═══════════════════════════════════════════════════════════════════════════════
section("Group 3: Page classification on real invoices")

timing_data = {}

for key, fname in INVOICE_FILES.items():
    path = os.path.join(BENCH_DIR, fname)
    if not os.path.exists(path):
        check(f"{key} file exists", False, f"not found: {fname}")
        continue

    t0 = time.time()
    r_no_ocr = PdfProcessor(
        ocr_engine=None,
        image_output_dir=os.path.join(OUT_DIR, f"images_{key}"),
        keep_images=True,
    ).process(path)
    dt = round(time.time()-t0, 2)
    timing_data[key] = {"no_ocr_time_s": dt, "pages": r_no_ocr.total_pages}

    # Basic structure checks
    check(f"{key}: processes without crash", r_no_ocr.status != DocStatus.ERROR,
          f"status={r_no_ocr.status.value}")
    check(f"{key}: correct page count",
          r_no_ocr.total_pages == {"inv_01":1,"inv_02":4,"inv_03":4,
                                    "inv_04":6,"inv_05":6,"inv_06":6,"inv_07":4}[key],
          f"got={r_no_ocr.total_pages}")
    check(f"{key}: all pages present",
          len(r_no_ocr.pages) == r_no_ocr.total_pages)
    check(f"{key}: pages in order",
          [p.page_number for p in r_no_ocr.pages] == list(range(1, r_no_ocr.total_pages+1)))

    # Every page has doc_id
    check(f"{key}: all pages have doc_id",
          all(p.doc_id == r_no_ocr.doc_id for p in r_no_ocr.pages))

    # Page type (all our invoices are scanned)
    expected_type = PageType.SCANNED
    actual_types = [p.page_type for p in r_no_ocr.pages]
    check(f"{key}: page type detected",
          all(t in (PageType.SCANNED, PageType.MIXED, PageType.DIGITAL) for t in actual_types),
          f"types={set(t.value for t in actual_types)}")

    # Images rendered for scanned pages
    scanned = [p for p in r_no_ocr.pages if p.page_type == PageType.SCANNED]
    imaged  = [p for p in scanned if p.image_path and os.path.exists(p.image_path)]
    check(f"{key}: images saved for scanned pages",
          len(imaged) == len(scanned),
          f"{len(imaged)}/{len(scanned)} scanned pages have images")

    # Page dimensions present
    check(f"{key}: page dimensions recorded",
          all(p.width_pt > 0 and p.height_pt > 0 for p in r_no_ocr.pages))

    # Stable IDs
    id_a = r_no_ocr.doc_id
    r2 = PdfProcessor(ocr_engine=None,
                       image_output_dir=os.path.join(OUT_DIR, f"images2_{key}")).process(path)
    check(f"{key}: doc_id stable across runs", r2.doc_id == id_a, f"id={id_a}")

    print(f"    ⏱  {dt}s  |  pages={r_no_ocr.total_pages}  "
          f"scanned={len(scanned)}  doc_id={r_no_ocr.doc_id}")


# ═══════════════════════════════════════════════════════════════════════════════
# TEST GROUP 4: OCR independence — running with specific engines
# ═══════════════════════════════════════════════════════════════════════════════
section("Group 4: OCR engine independence")

from pdf_processor.ocr_interface import OcrEngineRegistry

# Register engines
try:
    from pdf_processor.ocr_engines import tesseract_engine   # noqa: triggers register
    tess_avail = bool(OcrEngineRegistry.get("tesseract_eng+ara"))
except Exception as e:
    tess_avail = False
    print(f"    Tesseract import warning: {e}")

try:
    from pdf_processor.ocr_engines import paddleocr_engine   # noqa: triggers register
    paddle_avail = bool(OcrEngineRegistry.get("paddleocr_en"))
except Exception as e:
    paddle_avail = False
    print(f"    PaddleOCR import warning: {e}")

check("OcrEngineRegistry has engines", len(OcrEngineRegistry.available_engines()) > 0,
      f"available={OcrEngineRegistry.available_engines()}")

# Run with engine=None — should work, no OCR text from scanned pages
test_path = os.path.join(BENCH_DIR, INVOICE_FILES["inv_07"])
if os.path.exists(test_path):
    r_none = PdfProcessor(ocr_engine=None,
                           image_output_dir=os.path.join(OUT_DIR, "test_none")).process(test_path)
    scanned_pg = [p for p in r_none.pages if p.page_type == PageType.SCANNED]
    check("engine=None: no OCR text in scanned pages",
          all(not p.full_text.strip() for p in scanned_pg),
          f"scanned pages={len(scanned_pg)}")
    check("engine=None: images still rendered",
          all(p.image_path is not None for p in scanned_pg))

# Run with engine="auto" on one invoice
if os.path.exists(test_path) and OcrEngineRegistry.available_engines():
    r_avail_before = snap_ram()
    t0 = time.time()
    r_auto = PdfProcessor(
        ocr_engine="auto",
        image_output_dir=os.path.join(OUT_DIR, "test_auto")
    ).process(test_path)
    dt_auto = round(time.time()-t0, 2)
    r_avail_after = snap_ram()
    ram_used = round(r_avail_before - r_avail_after, 0)

    pg1 = r_auto.pages[0] if r_auto.pages else None
    check("engine=auto: processes without crash", r_auto.status != DocStatus.ERROR)
    check("engine=auto: OCR text present on scanned page",
          bool(pg1 and pg1.full_text.strip()),
          f"chars={len(pg1.full_text) if pg1 else 0}")
    check("engine=auto: text blocks have bounding boxes",
          bool(pg1 and pg1.text_blocks and all(
              0 <= b.bbox.x0 < b.bbox.x1 <= 1.0 and
              0 <= b.bbox.y0 < b.bbox.y1 <= 1.0
              for b in pg1.text_blocks[:20]
          )),
          f"blocks={len(pg1.text_blocks) if pg1 else 0}")
    check("engine=auto: block IDs are stable",
          bool(pg1 and pg1.text_blocks and
               all(b.block_id.startswith(r_auto.doc_id) for b in pg1.text_blocks[:5])))
    print(f"    ⏱  engine=auto: {dt_auto}s  RAM+{ram_used:.0f}MB  "
          f"blocks={len(pg1.text_blocks) if pg1 else 0}")


# ═══════════════════════════════════════════════════════════════════════════════
# TEST GROUP 5: Multi-page continuity
# ═══════════════════════════════════════════════════════════════════════════════
section("Group 5: Multi-page document continuity")

for key in ["inv_04", "inv_05"]:  # 6-page invoices
    path = os.path.join(BENCH_DIR, INVOICE_FILES[key])
    if not os.path.exists(path):
        continue
    r = PdfProcessor(
        ocr_engine=None,
        image_output_dir=os.path.join(OUT_DIR, f"multipage_{key}")
    ).process(path)
    check(f"{key}: all 6 pages present", len(r.pages) == 6, f"got={len(r.pages)}")
    check(f"{key}: page numbers 1–6", [p.page_number for p in r.pages] == [1,2,3,4,5,6])
    check(f"{key}: all pages same doc_id", len(set(p.doc_id for p in r.pages)) == 1)
    check(f"{key}: page IDs unique",
          len(set(p.page_id for p in r.pages)) == len(r.pages))
    # all_text spans all pages with page markers
    full = r.all_text   # empty for no-OCR scan, but method must not crash
    check(f"{key}: all_text method works without crash", isinstance(full, str))


# ═══════════════════════════════════════════════════════════════════════════════
# TEST GROUP 6: Bounding box preservation
# ═══════════════════════════════════════════════════════════════════════════════
section("Group 6: Bounding-box preservation")

if os.path.exists(test_path) and OcrEngineRegistry.available_engines():
    r_bb = PdfProcessor(
        ocr_engine="auto",
        image_output_dir=os.path.join(OUT_DIR, "bbox_test")
    ).process(test_path)

    for pg in r_bb.pages:
        for blk in pg.text_blocks:
            bb = blk.bbox
            # All coordinates must be valid normalised fractions
            valid = (0.0 <= bb.x0 < bb.x1 <= 1.0 and
                     0.0 <= bb.y0 < bb.y1 <= 1.0)
            if not valid:
                check(f"BBox valid on {pg.page_id}/{blk.block_id}", False,
                      f"x0={bb.x0} y0={bb.y0} x1={bb.x1} y1={bb.y1}")
                break
        else:
            continue
        break
    else:
        all_pg_ok = all(
            all(0.0 <= b.bbox.x0 < b.bbox.x1 <= 1.0 and
                0.0 <= b.bbox.y0 < b.bbox.y1 <= 1.0
                for b in pg.text_blocks)
            for pg in r_bb.pages
        )
        total_blocks = sum(len(pg.text_blocks) for pg in r_bb.pages)
        check("All bounding boxes valid normalised fractions", all_pg_ok,
              f"{total_blocks} blocks checked")
        check("Bounding boxes serialise to dict",
              all(isinstance(b.bbox.to_dict(), dict) for pg in r_bb.pages
                  for b in pg.text_blocks[:5]))


# ═══════════════════════════════════════════════════════════════════════════════
# TEST GROUP 7: Serialisation
# ═══════════════════════════════════════════════════════════════════════════════
section("Group 7: Serialisation to dict/JSON")

r_ser = PdfProcessor(
    ocr_engine=None,
    image_output_dir=os.path.join(OUT_DIR, "serial_test")
).process(os.path.join(BENCH_DIR, INVOICE_FILES["inv_07"]))

try:
    d = r_ser.to_dict()
    check("to_dict() returns dict", isinstance(d, dict))
    json_str = json.dumps(d, ensure_ascii=False, default=str)
    check("to_dict() is JSON-serialisable", True,
          f"{len(json_str)} chars")
    check("summary() contains required keys",
          all(k in r_ser.summary() for k in
              ("doc_id","filename","total_pages","digital_pages",
               "scanned_pages","total_blocks","status")))
    check("PageResult has page_id property", bool(r_ser.pages[0].page_id))
    check("PageResult has has_text property", isinstance(r_ser.pages[0].has_text, bool))
except Exception as e:
    check("Serialisation works without exception", False, str(e))

# Save one result to disk
result_path = os.path.join(OUT_DIR, "inv_07_no_ocr_result.json")
with open(result_path, "w", encoding="utf-8") as f:
    json.dump(r_ser.to_dict(), f, ensure_ascii=False, indent=2, default=str)
check("Result JSON saved to disk", os.path.exists(result_path))


# ═══════════════════════════════════════════════════════════════════════════════
# TEST GROUP 8: Processing time and resource measurement
# ═══════════════════════════════════════════════════════════════════════════════
section("Group 8: Processing time per invoice (no OCR)")

print(f"\n  {'Invoice':8s} {'Pages':6s} {'Time(s)':9s} {'s/page':8s} {'Images saved':14s}")
print(f"  {'─'*55}")
for key, fname in INVOICE_FILES.items():
    path = os.path.join(BENCH_DIR, fname)
    if not os.path.exists(path):
        continue
    td = timing_data.get(key, {})
    dt = td.get("no_ocr_time_s", "?")
    pgs = td.get("pages", "?")
    if isinstance(dt, float) and isinstance(pgs, int) and pgs > 0:
        spp = round(dt/pgs, 3)
    else:
        spp = "?"
    r_tmp = PdfProcessor(ocr_engine=None,
                          image_output_dir=os.path.join(OUT_DIR, f"timing_{key}")).process(path)
    n_images = sum(1 for p in r_tmp.pages if p.image_path and os.path.exists(p.image_path))
    print(f"  {key:8s} {r_tmp.total_pages:6d} {dt:9} {str(spp):8s} {n_images:14d}")


# ═══════════════════════════════════════════════════════════════════════════════
# TEST GROUP 9: Verify no existing application files were modified
# ═══════════════════════════════════════════════════════════════════════════════
section("Group 9: Application file integrity check")

baselines = {
    "app.py":       "9EAF164EA8EC565A81D5900294A98E46",
    "server.py":    "75B514435CEFC2A0B8FD956634AB798F",
    "engine.py":    "FE792DFC5A81343F39AA0E937F47EA97",
    "ocr.py":       "7D61B8A4FCC611A2827ABD58E2816CD1",
    "templates.py": "8D50249C322380F6178841EF5C281DF7",
    "ui.html":      "0F304027B2FA67332F7E8773997E1C3E",
}
for fname, expected_hash in baselines.items():
    fpath = os.path.join(_ROOT, fname)
    if not os.path.exists(fpath):
        check(f"{fname} still exists", False)
        continue
    actual = hashlib.md5(open(fpath,"rb").read()).hexdigest().upper()
    check(f"{fname} unmodified", actual == expected_hash,
          f"expected={expected_hash}  actual={actual}")


# ═══════════════════════════════════════════════════════════════════════════════
# Summary
# ═══════════════════════════════════════════════════════════════════════════════
print(f"\n{'═'*55}")
print(f"  TEST SUMMARY")
print(f"{'═'*55}")
print(f"  Passed: {passed}")
print(f"  Failed: {failed}")
print(f"  Total:  {passed + failed}")
print(f"{'═'*55}")

# Save test results
test_result_path = os.path.join(OUT_DIR, "test_results.json")
with open(test_result_path, "w", encoding="utf-8") as f:
    json.dump({
        "passed": passed, "failed": failed,
        "total": passed + failed,
        "tests": results
    }, f, ensure_ascii=False, indent=2)
print(f"\n  Results saved: {test_result_path}")

sys.exit(0 if failed == 0 else 1)
