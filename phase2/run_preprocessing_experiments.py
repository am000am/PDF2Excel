"""
Phase 2 — Preprocessing experiment runner.
Tests 7 pipelines × 7 invoices × 3 OCR engines.
Saves all results to phase2/results/preprocessing_comparison/.
Writes a comprehensive JSON + Markdown report.
No application files modified.
"""
import os, sys, io, subprocess, tempfile, json, time, re, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

import pdfplumber, numpy as np
from PIL import Image, ImageOps

# Import local preprocessing library
from preprocessing.preprocess import PIPELINES, apply_pipeline, detect_table_lines, line_coverage

BASE       = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PHASE2     = os.path.join(BASE, "phase2")
INV_DIR    = os.path.join(BASE, "benchmark", "invoices")
GT_DIR     = os.path.join(PHASE2, "ground_truth")
OUT_DIR    = os.path.join(PHASE2, "results", "preprocessing_comparison")
TESS_EXE   = os.path.join(BASE, "tesseract_bundle", "tesseract.exe")
TESS_DATA  = os.path.join(BASE, "tesseract_bundle", "tessdata")
os.environ["TESSDATA_PREFIX"] = TESS_DATA
os.makedirs(OUT_DIR, exist_ok=True)

INVOICES = [
    ("inv_01_mixed_summary.pdf",    ["arabic","mixed","scanned"],  "summary sheet"),
    ("inv_02_arabic_scanned_A.pdf", ["arabic","scanned"],          "AlSaif invoice A"),
    ("inv_03_arabic_scanned_B.pdf", ["arabic","scanned"],          "AlSaif invoice B"),
    ("inv_04_arabic_scanned_C.pdf", ["arabic","scanned"],          "AlSaif invoice C"),
    ("inv_05_arabic_scanned_D.pdf", ["arabic","scanned"],          "AlSaif invoice D"),
    ("inv_06_arabic_scanned_E.pdf", ["arabic","scanned"],          "AlSaif invoice E"),
    ("inv_07_mixed_scanned.pdf",    ["arabic","mixed","scanned"],  "SAIFM mixed invoice"),
]

PIPELINE_NAMES = list(PIPELINES.keys())


# ── Scoring helpers ───────────────────────────────────────────────────────────

def norm(t):
    if not t: return ""
    t = t.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    t = unicodedata.normalize("NFC", t)
    t = re.sub(r"[\u064B-\u065F\u0670]", "", t)
    return re.sub(r"\s+", " ", t).strip().lower()

def cer(ref, hyp):
    r, h = list(norm(ref)), list(norm(hyp))
    if not r: return 1.0 if h else 0.0
    d = list(range(len(h)+1))
    for i, rc in enumerate(r):
        nd = [i+1]+[0]*len(h)
        for j, hc in enumerate(h):
            nd[j+1] = d[j] if rc==hc else 1+min(d[j],d[j+1],nd[j])
        d = nd
    return round(d[len(h)]/len(r), 4)

def wer(ref, hyp):
    r, h = norm(ref).split(), norm(hyp).split()
    if not r: return 1.0 if h else 0.0
    d = list(range(len(h)+1))
    for i, rw in enumerate(r):
        nd = [i+1]+[0]*len(h)
        for j, hw in enumerate(h):
            nd[j+1] = d[j] if rw==hw else 1+min(d[j],d[j+1],nd[j])
        d = nd
    return round(d[len(h)]/len(r), 4)

def load_gt(inv_name):
    stem = os.path.splitext(inv_name)[0]
    for suffix in ["_p01_gt.txt", "_p01.txt"]:
        for directory in [GT_DIR, os.path.join(BASE, "benchmark", "ground_truth")]:
            p = os.path.join(directory, stem + suffix)
            if os.path.exists(p):
                raw = open(p, encoding="utf-8").read()
                return "\n".join(l for l in raw.split("\n") if not l.strip().startswith("#")).strip()
    return None

# ── Invoice field extraction helpers ─────────────────────────────────────────

FIELD_PATTERNS = {
    "invoice_number": [
        r"(?:invoice\s*(?:no|number|#)[:\s]*)([\w\-]+)",
        r"(?:رقم\s*الفاتورة[:\s]*)([\w\-]+)",
        r"\b(SAIFM\d+)\b",
        r"\b(OCT\d+)\b",
        r"\b(NOV\d+)\b",
        r"\b(26\d{6})\b",
    ],
    "date": [
        r"\b(\d{2}[/\-]\d{2}[/\-]\d{2,4})\b",
        r"\b(\d{4}[/\-]\d{2}[/\-]\d{2})\b",
        r"\b(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*\s+\d{4})\b",
    ],
    "amount": [
        r"\b(\d{1,3}(?:,\d{3})*\.\d{2})\b",
        r"\b(\d+\.\d{2})\b",
    ],
    "currency": [
        r"\b(SAR|USD|EUR|AED|EGP|KWD)\b",
        r"(?:ريال|SAR)",
    ],
}

def extract_fields(text):
    found = {}
    for field, patterns in FIELD_PATTERNS.items():
        for pat in patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                found[field] = m.group(1).strip() if m.lastindex else m.group(0).strip()
                break
    return found


# ── OCR engines ──────────────────────────────────────────────────────────────

def tess_ocr(img: Image.Image) -> tuple[str, float]:
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "page.png")
        ImageOps.autocontrast(img.convert("L"), cutoff=1).save(p)
        t0 = time.time()
        r = subprocess.run(
            [TESS_EXE, p, "stdout", "-l", "eng+ara", "--psm", "6", "--oem", "1"],
            capture_output=True, timeout=180
        )
        return r.stdout.decode("utf-8", "ignore").strip(), round(time.time()-t0, 2)

_paddle_cache = {}

def paddle_ocr(img: Image.Image, lang: str) -> tuple[str, float]:
    from paddleocr import PaddleOCR
    if lang not in _paddle_cache:
        _paddle_cache[lang] = PaddleOCR(use_angle_cls=False, lang=lang,
                                         use_gpu=False, show_log=False)
    ocr = _paddle_cache[lang]
    img_arr = np.array(img.convert("RGB"))
    t0 = time.time()
    result = ocr.ocr(img_arr, cls=False)
    dt = round(time.time()-t0, 2)
    lines = []
    if result and result[0]:
        for line in result[0]:
            if line and len(line) >= 2:
                txt = line[1][0] if isinstance(line[1],(list,tuple)) else str(line[1])
                lines.append(txt)
    return " ".join(lines), dt


def run_ocr(img: Image.Image) -> dict:
    """Run all three OCR engines on one image. Returns {engine: (text, time)}."""
    results = {}
    text_t, dt_t = tess_ocr(img)
    results["tesseract"]    = (text_t, dt_t)
    text_pe, dt_pe = paddle_ocr(img, "en")
    results["paddleocr_en"] = (text_pe, dt_pe)
    text_pa, dt_pa = paddle_ocr(img, "ar")
    results["paddleocr_ar"] = (text_pa, dt_pa)
    return results


# ── GPU / RAM snapshots ───────────────────────────────────────────────────────

def snap_resources():
    vram, gpu = None, None
    try:
        out = subprocess.check_output(
            ["nvidia-smi","--query-gpu=memory.used,utilization.gpu",
             "--format=csv,noheader,nounits"], stderr=subprocess.DEVNULL, timeout=5
        ).decode().strip().split(",")
        vram, gpu = int(out[0].strip()), int(out[1].strip())
    except Exception:
        pass
    import ctypes
    class M(ctypes.Structure):
        _fields_=[("dwLength",ctypes.c_ulong),("dwMemoryLoad",ctypes.c_ulong),
                  ("ullTotalPhys",ctypes.c_ulonglong),("ullAvailPhys",ctypes.c_ulonglong),
                  ("ullTotalPageFile",ctypes.c_ulonglong),("ullAvailPageFile",ctypes.c_ulonglong),
                  ("ullTotalVirtual",ctypes.c_ulonglong),("ullAvailVirtual",ctypes.c_ulonglong),
                  ("sullAvailExtendedVirtual",ctypes.c_ulonglong)]
    m=M(); m.dwLength=ctypes.sizeof(m)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    ram_avail = round(m.ullAvailPhys/1024**2, 0)
    return {"vram_mib": vram, "gpu_util_pct": gpu, "ram_avail_mb": ram_avail}


# ── Main experiment ────────────────────────────────────────────────────────────

def benchmark_invoice(inv_name, tags, desc):
    path = os.path.join(INV_DIR, inv_name)
    if not os.path.exists(path):
        return {"file": inv_name, "error": "not_found"}

    stem = os.path.splitext(inv_name)[0]
    gt = load_gt(inv_name)
    print(f"\n{'='*55}")
    print(f"  {inv_name}")
    print(f"  GT: {'YES ('+str(len(gt))+' chars)' if gt else 'NOT AVAILABLE'}")
    print(f"{'='*55}")

    with pdfplumber.open(path) as pdf:
        img_orig = pdf.pages[0].to_image(resolution=200).original.convert("RGB")

    # Analyse line coverage on original
    h_mask, v_mask = detect_table_lines(img_orig)
    coverage = line_coverage(h_mask, v_mask)
    print(f"  Line coverage: H={coverage['horizontal_pct']}%  V={coverage['vertical_pct']}%  Total={coverage['total_pct']}%")

    result = {
        "file": inv_name, "tags": tags, "desc": desc,
        "image_px": f"{img_orig.width}×{img_orig.height}",
        "line_coverage": coverage,
        "gt_available": bool(gt),
        "pipelines": {}
    }

    for pipe_name in PIPELINE_NAMES:
        print(f"\n  Pipeline: {pipe_name}")
        t_pipe = time.time()
        try:
            proc_img = apply_pipeline(img_orig, pipe_name)
        except Exception as e:
            print(f"    Pipeline error: {e}")
            result["pipelines"][pipe_name] = {"error": str(e)}
            continue
        pipe_time = round(time.time()-t_pipe, 2)

        # Save preprocessed image for visual inspection
        thumb = proc_img.copy()
        thumb.thumbnail((600, 850))
        img_out = os.path.join(OUT_DIR, f"{stem}_p01_{pipe_name}.png")
        thumb.save(img_out)

        resources = snap_resources()
        ocr_results = run_ocr(proc_img)

        pipe_data = {
            "preprocessing_time_s": pipe_time,
            "resources": resources,
            "engines": {}
        }

        for eng, (text, ocr_time) in ocr_results.items():
            fields = extract_fields(text)
            entry = {
                "text": text,
                "char_count": len(text),
                "ocr_time_s": ocr_time,
                "fields_found": fields,
                "cer": None, "wer": None
            }
            if gt:
                entry["cer"] = cer(gt, text)
                entry["wer"] = wer(gt, text)

            # Print one-liner
            cer_s = f"CER={entry['cer']:.3f}" if entry["cer"] is not None else "no GT"
            print(f"    {eng:20s}: {ocr_time:.1f}s  {len(text):5d} chars  {cer_s}  "
                  f"inv#={fields.get('invoice_number','—')}  "
                  f"amt={fields.get('amount','—')}  ccy={fields.get('currency','—')}")

            # Save text
            txt_out = os.path.join(OUT_DIR, f"{stem}_p01_{pipe_name}_{eng}.txt")
            with open(txt_out, "w", encoding="utf-8") as f:
                f.write(text)

            pipe_data["engines"][eng] = entry

        result["pipelines"][pipe_name] = pipe_data

    return result


# ── Report ─────────────────────────────────────────────────────────────────────

def write_report(all_results):
    # JSON
    json_path = os.path.join(PHASE2, "results", "preprocessing_report.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({"generated": time.strftime("%Y-%m-%d %H:%M"), "invoices": all_results},
                  f, ensure_ascii=False, indent=2, default=str)

    # Markdown summary
    md_path = os.path.join(PHASE2, "results", "preprocessing_report.md")
    with open(md_path, "w", encoding="utf-8") as f:
        w = f.write
        w("# Phase 2 Preprocessing Experiment Report\n\n")
        w(f"Generated: {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n")

        w("## Pipeline Descriptions\n\n")
        descriptions = {
            "original":   "No preprocessing — baseline",
            "pipeline_A": "Autocontrast + unsharp mask (lightweight)",
            "pipeline_B": "Table-line removal (inpaint) + Sauvola binarisation",
            "pipeline_C": "Table-line removal + adaptive threshold + median denoise",
            "pipeline_D": "CLAHE equalisation + Otsu binarisation",
            "pipeline_E": "Deskew + autocontrast + unsharp mask",
            "pipeline_F": "Deskew + line removal + Sauvola + median denoise (most aggressive)",
        }
        for name, desc in descriptions.items():
            w(f"- **{name}**: {desc}\n")
        w("\n")

        for r in all_results:
            if "error" in r:
                w(f"### {r['file']} — ERROR: {r['error']}\n\n")
                continue
            w(f"## {r['file']}\n")
            w(f"Tags: `{', '.join(r['tags'])}`  |  {r['desc']}  |  {r['image_px']} px\n\n")
            w(f"Line coverage: H={r['line_coverage']['horizontal_pct']}%  "
              f"V={r['line_coverage']['vertical_pct']}%  "
              f"Total={r['line_coverage']['total_pct']}%\n\n")

            # CER table
            if r.get("gt_available"):
                w("### CER by Pipeline and Engine (lower is better)\n\n")
                w("| Pipeline | Tesseract | PaddleOCR en | PaddleOCR ar |\n")
                w("|----------|-----------|--------------|---------------|\n")
                for pipe, pd in r["pipelines"].items():
                    if "error" in pd: w(f"| {pipe} | ERROR | — | — |\n"); continue
                    def cer_s(eng): return f"{pd['engines'][eng]['cer']:.3f}" if pd.get("engines",{}).get(eng,{}).get("cer") is not None else "—"
                    w(f"| {pipe} | {cer_s('tesseract')} | {cer_s('paddleocr_en')} | {cer_s('paddleocr_ar')} |\n")
                w("\n")

            # Timing table
            w("### Processing Time per Page (seconds)\n\n")
            w("| Pipeline | Preprocess | Tesseract | PaddleOCR en | PaddleOCR ar | Total |\n")
            w("|----------|------------|-----------|--------------|--------------|-------|\n")
            for pipe, pd in r["pipelines"].items():
                if "error" in pd: continue
                pp = pd["preprocessing_time_s"]
                def t(eng): return pd["engines"].get(eng,{}).get("ocr_time_s","?")
                total = round(pp + (t("tesseract") or 0) + (t("paddleocr_en") or 0) + (t("paddleocr_ar") or 0), 1)
                w(f"| {pipe} | {pp} | {t('tesseract')} | {t('paddleocr_en')} | {t('paddleocr_ar')} | {total} |\n")
            w("\n")

            # Field recognition summary
            w("### Key Field Recognition (best pipeline per engine)\n\n")
            w("| Engine | Best pipeline | Invoice # found | Amount found | Currency |\n")
            w("|--------|--------------|-----------------|--------------|----------|\n")
            for eng in ["tesseract","paddleocr_en","paddleocr_ar"]:
                best_pipe, best_inv, best_amt, best_ccy = "original","—","—","—"
                best_cer = 999
                for pipe, pd in r["pipelines"].items():
                    if "error" in pd: continue
                    ed = pd.get("engines",{}).get(eng,{})
                    c = ed.get("cer", 999)
                    if c is not None and c < best_cer:
                        best_cer = c
                        best_pipe = pipe
                        f = ed.get("fields_found",{})
                        best_inv = f.get("invoice_number","—")
                        best_amt = f.get("amount","—")
                        best_ccy = f.get("currency","—")
                w(f"| {eng} | {best_pipe} | {best_inv} | {best_amt} | {best_ccy} |\n")
            w("\n")

    print(f"\nReports written:")
    print(f"  {json_path}")
    print(f"  {md_path}")
    return json_path, md_path


def main():
    print("Phase 2 — Preprocessing Experiments")
    print("="*55)
    r0 = snap_resources()
    print(f"Baseline: VRAM={r0['vram_mib']} MiB  RAM avail={r0['ram_avail_mb']:.0f} MB\n")

    # Pre-init PaddleOCR
    print("Initialising PaddleOCR models...")
    paddle_ocr(Image.new("RGB",(100,50),"white"), "en")
    paddle_ocr(Image.new("RGB",(100,50),"white"), "ar")
    print("Ready\n")

    all_results = []
    for inv_name, tags, desc in INVOICES:
        r = benchmark_invoice(inv_name, tags, desc)
        all_results.append(r)

    write_report(all_results)
    print("\nPhase 2 experiments complete.")


if __name__ == "__main__":
    main()
