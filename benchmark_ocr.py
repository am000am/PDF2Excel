"""
Phase 1 — OCR Benchmark
Compares Tesseract (bundled) vs PaddleOCR 2.9.1 (CPU) on real invoice samples.

Usage:
    venv311\Scripts\python.exe benchmark_ocr.py

Outputs:
    benchmark\ground_truth\        — ground-truth files (created on first run, edit manually)
    benchmark\results\             — per-file OCR output from each engine
    benchmark\benchmark_report.json
    benchmark\benchmark_report.md
"""

import os, sys, io, re, json, time, subprocess, tempfile, hashlib, unicodedata, traceback
import threading

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

import pdfplumber
import numpy as np
from PIL import Image, ImageOps, ImageFilter

# ── Paths ───────────────────────────────────────────────────────────────────

BASE       = os.path.dirname(os.path.abspath(__file__))
BENCH_DIR  = os.path.join(BASE, "benchmark")
INV_DIR    = os.path.join(BENCH_DIR, "invoices")
GT_DIR     = os.path.join(BENCH_DIR, "ground_truth")
RES_DIR    = os.path.join(BENCH_DIR, "results")
TESS_EXE   = os.path.join(BASE, "tesseract_bundle", "tesseract.exe")
TESS_DATA  = os.path.join(BASE, "tesseract_bundle", "tessdata")
os.environ["TESSDATA_PREFIX"] = TESS_DATA

for d in (GT_DIR, RES_DIR):
    os.makedirs(d, exist_ok=True)

# ── Invoice catalogue with manually-specified tags ───────────────────────────

INVOICES = [
    # (filename,  tags,                       notes)
    ("inv_01_mixed_summary.pdf",    ["arabic","mixed","digital"],
     "1-page summary sheet, vendor AlSaif, invoice list with numbers/amounts"),
    ("inv_02_arabic_scanned_A.pdf", ["arabic","scanned"],
     "4-page scanned Arabic invoice, AlSaif transport"),
    ("inv_03_arabic_scanned_B.pdf", ["arabic","scanned"],
     "4-page scanned Arabic invoice, AlSaif transport"),
    ("inv_04_arabic_scanned_C.pdf", ["arabic","scanned","multipage"],
     "6-page scanned Arabic invoice, AlSaif transport"),
    ("inv_05_arabic_scanned_D.pdf", ["arabic","scanned","multipage"],
     "6-page scanned Arabic invoice, AlSaif transport"),
    ("inv_06_arabic_scanned_E.pdf", ["arabic","scanned"],
     "6-page scanned Arabic invoice, AlSaif transport"),
    ("inv_07_mixed_scanned.pdf",    ["arabic","mixed","scanned"],
     "4-page scanned Arabic/mixed invoice, SAIFM company"),
]

# ── GPU monitor ──────────────────────────────────────────────────────────────

def gpu_vram():
    try:
        out = subprocess.check_output(
            ["nvidia-smi","--query-gpu=memory.used,utilization.gpu",
             "--format=csv,noheader,nounits"],
            stderr=subprocess.DEVNULL, timeout=5
        ).decode().strip()
        parts = out.split(",")
        return int(parts[0].strip()), int(parts[1].strip())
    except Exception:
        return None, None

def ram_avail_mb():
    import ctypes
    class M(ctypes.Structure):
        _fields_ = [("dwLength",ctypes.c_ulong),("dwMemoryLoad",ctypes.c_ulong),
                    ("ullTotalPhys",ctypes.c_ulonglong),("ullAvailPhys",ctypes.c_ulonglong),
                    ("ullTotalPageFile",ctypes.c_ulonglong),("ullAvailPageFile",ctypes.c_ulonglong),
                    ("ullTotalVirtual",ctypes.c_ulonglong),("ullAvailVirtual",ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual",ctypes.c_ulonglong)]
    m=M(); m.dwLength=ctypes.sizeof(m)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return round(m.ullAvailPhys/1024**2,0), round(m.ullTotalPhys/1024**2,0)

# ── Text metrics ─────────────────────────────────────────────────────────────

def norm_text(t):
    """Normalise for comparison: strip diacritics, collapse whitespace, lower."""
    if not t:
        return ""
    # Arabic-Indic digits → ASCII
    t = t.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    # Unicode normalisation (NFC)
    t = unicodedata.normalize("NFC", t)
    # Remove Arabic diacritics (harakat)
    t = re.sub(r"[\u064B-\u065F\u0670]", "", t)
    # Collapse whitespace
    t = re.sub(r"\s+", " ", t).strip().lower()
    return t

def cer(ref, hyp):
    """Character Error Rate using edit distance."""
    r, h = list(norm_text(ref)), list(norm_text(hyp))
    if not r:
        return 1.0 if h else 0.0
    # Wagner-Fischer DP
    d = list(range(len(h)+1))
    for i, rc in enumerate(r):
        nd = [i+1] + [0]*len(h)
        for j, hc in enumerate(h):
            if rc == hc:
                nd[j+1] = d[j]
            else:
                nd[j+1] = 1 + min(d[j], d[j+1], nd[j])
        d = nd
    return d[len(h)] / len(r)

def wer(ref, hyp):
    """Word Error Rate."""
    r = norm_text(ref).split()
    h = norm_text(hyp).split()
    if not r:
        return 1.0 if h else 0.0
    d = list(range(len(h)+1))
    for i, rw in enumerate(r):
        nd = [i+1] + [0]*len(h)
        for j, hw in enumerate(h):
            if rw == hw:
                nd[j+1] = d[j]
            else:
                nd[j+1] = 1 + min(d[j], d[j+1], nd[j])
        d = nd
    return d[len(h)] / len(r)

def find_key_values(text, keys):
    """
    Try to find specific invoice field values in extracted text.
    Returns dict: {key: found_value_or_None}
    """
    results = {}
    for key, patterns in keys.items():
        found = None
        for pat in patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                found = m.group(1).strip() if m.lastindex else m.group(0).strip()
                break
        results[key] = found
    return results

# ── Tesseract OCR ─────────────────────────────────────────────────────────────

def tess_ocr_page(img, lang="eng+ara", psm=6, dpi=200):
    """Run Tesseract on a PIL image, return (text, time_s)."""
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "page.png")
        gray = ImageOps.autocontrast(img.convert("L"), cutoff=1)
        gray.save(p)
        t0 = time.time()
        r = subprocess.run(
            [TESS_EXE, p, "stdout", "-l", lang, "--psm", str(psm), "--oem", "1"],
            capture_output=True, timeout=180, env={**os.environ}
        )
        dt = round(time.time()-t0, 2)
        text = r.stdout.decode("utf-8", "ignore").strip()
        return text, dt

def tess_ocr_pdf_page(pdf_path, page_idx, dpi=200):
    """Extract one page from a PDF and OCR it with Tesseract."""
    with pdfplumber.open(pdf_path) as pdf:
        img = pdf.pages[page_idx].to_image(resolution=dpi).original.convert("RGB")
    return tess_ocr_page(img)

# ── PaddleOCR ────────────────────────────────────────────────────────────────

_paddle_ocr_cache = {}

def get_paddle_ocr(lang):
    """Get cached PaddleOCR instance for a language."""
    if lang not in _paddle_ocr_cache:
        from paddleocr import PaddleOCR
        _paddle_ocr_cache[lang] = PaddleOCR(
            use_angle_cls=False, lang=lang,
            use_gpu=False, show_log=False
        )
    return _paddle_ocr_cache[lang]

def paddle_ocr_page(img, lang="en"):
    """Run PaddleOCR on a PIL image, return (text, time_s)."""
    img_arr = np.array(img.convert("RGB"))
    t0 = time.time()
    ocr = get_paddle_ocr(lang)
    result = ocr.ocr(img_arr, cls=False)
    dt = round(time.time()-t0, 2)
    lines = []
    if result and result[0]:
        for line in result[0]:
            if line and len(line) >= 2:
                txt = line[1][0] if isinstance(line[1],(list,tuple)) else str(line[1])
                lines.append(txt)
    return " ".join(lines), dt

def paddle_ocr_pdf_page(pdf_path, page_idx, dpi=200, lang="en"):
    with pdfplumber.open(pdf_path) as pdf:
        img = pdf.pages[page_idx].to_image(resolution=dpi).original.convert("RGB")
    return paddle_ocr_page(img, lang)

# ── Digital PDF extraction ──────────────────────────────────────────────────

def pdfplumber_page(pdf_path, page_idx):
    """Extract text from a digital PDF page using pdfplumber."""
    t0 = time.time()
    with pdfplumber.open(pdf_path) as pdf:
        pg = pdf.pages[page_idx]
        text = pg.extract_text(x_tolerance=1) or ""
    dt = round(time.time()-t0, 3)
    return text.strip(), dt

# ── Ground truth management ──────────────────────────────────────────────────

def gt_path(inv_name, page_idx):
    stem = os.path.splitext(inv_name)[0]
    return os.path.join(GT_DIR, f"{stem}_p{page_idx+1:02d}.txt")

def load_gt(inv_name, page_idx):
    p = gt_path(inv_name, page_idx)
    if os.path.exists(p):
        return open(p, encoding="utf-8").read().strip()
    return None

def save_gt_placeholder(inv_name, page_idx, ocr_text):
    """Save a GT placeholder pre-filled with OCR text for manual correction."""
    p = gt_path(inv_name, page_idx)
    if not os.path.exists(p):
        with open(p, "w", encoding="utf-8") as f:
            f.write("# GROUND TRUTH — edit this file manually.\n")
            f.write("# Delete lines starting with # before scoring.\n")
            f.write("# Paste the correct text from the invoice here.\n\n")
            f.write(ocr_text)
        return True
    return False

def clean_gt(raw):
    """Remove comment lines from GT file."""
    lines = [l for l in raw.split("\n") if not l.strip().startswith("#")]
    return "\n".join(lines).strip()

# ── Single-invoice benchmark ──────────────────────────────────────────────────

def benchmark_invoice(inv_name, tags, notes, results_dir):
    path = os.path.join(INV_DIR, inv_name)
    if not os.path.exists(path):
        return {"file": inv_name, "error": "file_not_found"}

    print(f"\n{'='*60}")
    print(f"  {inv_name}")
    print(f"  Tags: {', '.join(tags)}")
    print(f"  Notes: {notes}")
    print(f"{'='*60}")

    result = {
        "file": inv_name,
        "tags": tags,
        "notes": notes,
        "pages": 0,
        "is_digital": "digital" in tags,
        "pages_tested": [],
        "engine_totals": {}
    }

    with pdfplumber.open(path) as pdf:
        total_pages = len(pdf.pages)
        result["pages"] = total_pages
        # Test first page only for scanned (expensive), all pages for digital single-page
        pages_to_test = [0] if "scanned" in tags else list(range(min(total_pages, 2)))

    r_avail_before, r_total = ram_avail_mb()
    vram_before, gpu_util_before = gpu_vram()

    for pg_idx in pages_to_test:
        print(f"\n  Page {pg_idx+1}/{total_pages}")
        page_result = {"page": pg_idx+1, "engines": {}}

        # ── Digital path (pdfplumber) ──
        if "digital" in tags:
            print("    [pdfplumber] extracting...", end=" ", flush=True)
            try:
                text, dt = pdfplumber_page(path, pg_idx)
                print(f"done ({dt}s, {len(text)} chars)")
                page_result["engines"]["pdfplumber"] = {
                    "text": text, "time_s": dt, "char_count": len(text),
                    "error": None
                }
                # Save GT placeholder
                if save_gt_placeholder(inv_name, pg_idx, text):
                    print(f"    -> GT placeholder created: {gt_path(inv_name, pg_idx)}")
            except Exception as e:
                print(f"ERROR: {e}")
                page_result["engines"]["pdfplumber"] = {"error": str(e)}

        # ── Tesseract ──
        print("    [tesseract eng+ara] ...", end=" ", flush=True)
        try:
            vr1, gu1 = gpu_vram()
            text_tess, dt_tess = tess_ocr_pdf_page(path, pg_idx, dpi=200)
            vr2, gu2 = gpu_vram()
            r_avail_after, _ = ram_avail_mb()
            ram_used = round((r_avail_before - r_avail_after), 0)
            print(f"done ({dt_tess}s, {len(text_tess)} chars, RAM+{ram_used:.0f}MB)")
            page_result["engines"]["tesseract"] = {
                "text": text_tess, "time_s": dt_tess, "char_count": len(text_tess),
                "ram_delta_mb": ram_used, "vram_mib": vr2,
                "gpu_util_pct": gu2, "error": None
            }
            if save_gt_placeholder(inv_name, pg_idx, text_tess):
                print(f"    -> GT placeholder created (Tesseract): {gt_path(inv_name, pg_idx)}")
        except Exception as e:
            traceback.print_exc()
            print(f"ERROR: {e}")
            page_result["engines"]["tesseract"] = {"error": str(e)}

        # ── PaddleOCR (English model) ──
        print("    [paddleocr en] ...", end=" ", flush=True)
        try:
            vr1, gu1 = gpu_vram()
            r0, _ = ram_avail_mb()
            text_pe, dt_pe = paddle_ocr_pdf_page(path, pg_idx, dpi=200, lang="en")
            vr2, gu2 = gpu_vram()
            r1, _ = ram_avail_mb()
            ram_used_pe = round((r0 - r1), 0)
            print(f"done ({dt_pe}s, {len(text_pe)} chars, RAM+{ram_used_pe:.0f}MB)")
            page_result["engines"]["paddleocr_en"] = {
                "text": text_pe, "time_s": dt_pe, "char_count": len(text_pe),
                "ram_delta_mb": ram_used_pe, "vram_mib": vr2, "gpu_util_pct": gu2,
                "error": None
            }
        except Exception as e:
            traceback.print_exc()
            print(f"ERROR: {e}")
            page_result["engines"]["paddleocr_en"] = {"error": str(e)}

        # ── PaddleOCR (Arabic model) ──
        print("    [paddleocr ar] ...", end=" ", flush=True)
        try:
            vr1, gu1 = gpu_vram()
            r0, _ = ram_avail_mb()
            text_pa, dt_pa = paddle_ocr_pdf_page(path, pg_idx, dpi=200, lang="ar")
            vr2, gu2 = gpu_vram()
            r1, _ = ram_avail_mb()
            ram_used_pa = round((r0 - r1), 0)
            print(f"done ({dt_pa}s, {len(text_pa)} chars, RAM+{ram_used_pa:.0f}MB)")
            page_result["engines"]["paddleocr_ar"] = {
                "text": text_pa, "time_s": dt_pa, "char_count": len(text_pa),
                "ram_delta_mb": ram_used_pa, "vram_mib": vr2, "gpu_util_pct": gu2,
                "error": None
            }
        except Exception as e:
            print(f"ERROR: {e}")
            page_result["engines"]["paddleocr_ar"] = {"error": str(e)}

        # ── Score against ground truth ──
        gt_raw = load_gt(inv_name, pg_idx)
        if gt_raw:
            gt_clean = clean_gt(gt_raw)
            print(f"    Scoring against GT ({len(gt_clean)} chars)...")
            for eng_name, eng_data in page_result["engines"].items():
                if eng_data.get("error") or not eng_data.get("text"):
                    continue
                c = cer(gt_clean, eng_data["text"])
                w = wer(gt_clean, eng_data["text"])
                eng_data["cer"] = round(c, 4)
                eng_data["wer"] = round(w, 4)
                print(f"      {eng_name:20s}: CER={c:.3f}  WER={w:.3f}")
        else:
            print(f"    No GT yet — run again after editing {gt_path(inv_name, pg_idx)}")

        # Save page text extracts
        for eng_name, eng_data in page_result["engines"].items():
            if eng_data.get("text"):
                txt_path = os.path.join(RES_DIR, f"{os.path.splitext(inv_name)[0]}_p{pg_idx+1:02d}_{eng_name}.txt")
                with open(txt_path, "w", encoding="utf-8") as f:
                    f.write(eng_data["text"])

        result["pages_tested"].append(page_result)

    # Aggregate per-engine totals
    for eng in ["pdfplumber", "tesseract", "paddleocr_en", "paddleocr_ar"]:
        times = [p["engines"].get(eng,{}).get("time_s") for p in result["pages_tested"] if p["engines"].get(eng,{}).get("time_s")]
        cers  = [p["engines"].get(eng,{}).get("cer")    for p in result["pages_tested"] if p["engines"].get(eng,{}).get("cer") is not None]
        wers  = [p["engines"].get(eng,{}).get("wer")    for p in result["pages_tested"] if p["engines"].get(eng,{}).get("wer") is not None]
        if times:
            result["engine_totals"][eng] = {
                "total_time_s": round(sum(times),2),
                "avg_time_s_per_page": round(sum(times)/len(times),2),
                "avg_cer": round(sum(cers)/len(cers),4) if cers else None,
                "avg_wer": round(sum(wers)/len(wers),4) if wers else None,
                "pages_scored": len(cers)
            }

    return result

# ── Qwen3 inference timing ────────────────────────────────────────────────────

def test_qwen3_inference(text_sample):
    """
    Test Qwen3:4b extraction on a sample text block.
    Returns timing, VRAM, GPU utilization metrics.
    """
    import urllib.request
    OLLAMA = "http://localhost:11434"
    def ollama_ok():
        try: urllib.request.urlopen(OLLAMA, timeout=3); return True
        except: return False

    if not ollama_ok():
        return {"error": "ollama_not_running"}

    prompt = (
        "/no_think\n"
        "Extract the following fields from the invoice text. "
        "Return ONLY valid JSON. Use null for missing fields.\n"
        "Fields: invoice_number, invoice_date, vendor_name, total_amount, vat_amount, currency\n\n"
        f"Invoice text:\n{text_sample[:2000]}\n\nJSON:"
    )

    results = {}
    for num_predict in [500, 1000, 1500]:
        body = json.dumps({
            "model": "qwen3:4b",
            "prompt": prompt,
            "stream": False,
            "think": False,
            "options": {"num_ctx": 2048, "num_predict": num_predict, "temperature": 0}
        }).encode()
        req = urllib.request.Request(OLLAMA+"/api/generate", data=body,
                                      headers={"Content-Type":"application/json"}, method="POST")
        vr_before, gu_before = gpu_vram()
        r_before, _ = ram_avail_mb()
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=240) as r:
                raw = r.read().decode()
            obj = json.loads(raw)
            dt = round(time.time()-t0, 1)
            vr_after, gu_after = gpu_vram()
            r_after, _ = ram_avail_mb()

            resp = obj.get("response","")
            # Try to extract JSON from response
            extracted = None
            m = re.search(r'\{[^{}]*\}', resp, re.DOTALL)
            if m:
                try: extracted = json.loads(m.group())
                except: pass

            results[f"num_predict_{num_predict}"] = {
                "time_s": dt,
                "done_reason": obj.get("done_reason"),
                "response_chars": len(resp),
                "json_extracted": extracted,
                "json_success": bool(extracted),
                "vram_mib": vr_after,
                "gpu_util_pct": gu_after,
                "vram_delta_mib": (vr_after - vr_before) if vr_before and vr_after else None,
                "ram_delta_mb": round((r_before - r_after),0) if r_before else None,
            }
            print(f"    num_predict={num_predict:5d}: {dt}s  done={obj.get('done_reason')}  "
                  f"json={'OK' if extracted else 'NO'}  vram={vr_after}MiB  gpu={gu_after}%")
        except Exception as e:
            results[f"num_predict_{num_predict}"] = {"error": str(e)}
            print(f"    num_predict={num_predict:5d}: ERROR {e}")

    return results

# ── Concurrent workload test ──────────────────────────────────────────────────

def test_concurrent_ocr_ollama(ocr_text_sample):
    """
    Measure CPU + RAM while running PaddleOCR (CPU) alongside Ollama (GPU).
    Not truly concurrent — we measure the resource footprint of each
    running in sequence, then estimate if concurrent would be safe.
    """
    print("\n  [Concurrent resource test]")
    # Measure PaddleOCR alone
    r0, _ = ram_avail_mb()
    vr0, gu0 = gpu_vram()
    t0 = time.time()
    ocr = get_paddle_ocr("en")
    sample_img = np.ones((600, 800, 3), dtype=np.uint8) * 255
    ocr.ocr(sample_img, cls=False)
    dt_ocr = round(time.time()-t0, 1)
    r1, _ = ram_avail_mb()
    vr1, gu1 = gpu_vram()
    paddle_ram_mb = round((r0 - r1), 0)
    print(f"    PaddleOCR alone: {dt_ocr}s  RAM+{paddle_ram_mb:.0f}MB  VRAM={vr1}MiB  GPU={gu1}%")

    # Qwen3 is on GPU, PaddleOCR on CPU — no VRAM conflict
    # Combined RAM estimate
    combined_ram = paddle_ram_mb  # OCR RAM from above measurement
    r_avail_now, r_total = ram_avail_mb()
    safe = r_avail_now > (combined_ram + 500)  # 500 MB safety margin

    return {
        "paddleocr_cpu_ram_mb": paddle_ram_mb,
        "paddleocr_time_s": dt_ocr,
        "ollama_gpu_vram_mib": vr0 if vr0 else "not_loaded",
        "ram_available_mb": r_avail_now,
        "concurrent_safe": safe,
        "note": "PaddleOCR runs on CPU, Ollama on GPU. No VRAM conflict. "
                "Concurrent execution is safe as long as RAM remains available."
    }

# ── Report generation ─────────────────────────────────────────────────────────

def write_report(all_results, qwen3_results, concurrent_results):
    # JSON
    full = {
        "benchmark_date": time.strftime("%Y-%m-%d %H:%M:%S"),
        "invoices": all_results,
        "qwen3_inference": qwen3_results,
        "concurrent_workload": concurrent_results
    }
    json_path = os.path.join(BENCH_DIR, "benchmark_report.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(full, f, ensure_ascii=False, indent=2, default=str)

    # Markdown
    md_path = os.path.join(BENCH_DIR, "benchmark_report.md")
    with open(md_path, "w", encoding="utf-8") as f:
        w = f.write

        w("# Phase 1 OCR Benchmark Report\n\n")
        w(f"Generated: {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n")

        w("## Dataset Inventory\n\n")
        w("| File | Tags | Pages | Type |\n")
        w("|------|------|-------|------|\n")
        for r in all_results:
            if "error" not in r:
                w(f"| {r['file']} | {', '.join(r['tags'])} | {r['pages']} | "
                  f"{'Digital' if r['is_digital'] else 'Scanned'} |\n")

        w("\n## Per-Invoice Results\n\n")
        for r in all_results:
            if "error" in r:
                w(f"### {r['file']}\nERROR: {r['error']}\n\n")
                continue
            w(f"### {r['file']}\n")
            w(f"Tags: `{', '.join(r['tags'])}`  \nNotes: {r['notes']}\n\n")
            for pg in r.get("pages_tested",[]):
                w(f"**Page {pg['page']}**\n\n")
                w("| Engine | Time (s) | Chars | CER | WER | RAM MB |\n")
                w("|--------|----------|-------|-----|-----|--------|\n")
                for eng, ed in pg.get("engines",{}).items():
                    if ed.get("error"):
                        w(f"| {eng} | ERROR | — | — | — | — |\n")
                    else:
                        cer_v = f"{ed['cer']:.3f}" if ed.get("cer") is not None else "no GT"
                        wer_v = f"{ed['wer']:.3f}" if ed.get("wer") is not None else "no GT"
                        w(f"| {eng} | {ed.get('time_s','?')} | {ed.get('char_count','?')} | "
                          f"{cer_v} | {wer_v} | {ed.get('ram_delta_mb','?')} |\n")
                w("\n")

            if r.get("engine_totals"):
                w("**Totals:**\n\n")
                w("| Engine | Total Time (s) | Avg/page (s) | Avg CER | Avg WER |\n")
                w("|--------|----------------|--------------|---------|----------|\n")
                for eng, tot in r["engine_totals"].items():
                    cer_v = f"{tot['avg_cer']:.3f}" if tot.get('avg_cer') is not None else "no GT"
                    wer_v = f"{tot['avg_wer']:.3f}" if tot.get('avg_wer') is not None else "no GT"
                    w(f"| {eng} | {tot['total_time_s']} | {tot['avg_time_s_per_page']} | "
                      f"{cer_v} | {wer_v} |\n")
                w("\n")

        w("## Qwen3:4B Inference Performance\n\n")
        if isinstance(qwen3_results, dict) and "error" not in qwen3_results:
            w("| num_predict | Time (s) | Done reason | JSON OK | VRAM (MiB) | GPU util% |\n")
            w("|-------------|----------|-------------|---------|------------|----------|\n")
            for k,v in qwen3_results.items():
                if "error" in v:
                    w(f"| {k} | ERROR | — | — | — | — |\n")
                else:
                    w(f"| {k} | {v.get('time_s','?')} | {v.get('done_reason','?')} | "
                      f"{'YES' if v.get('json_success') else 'NO'} | "
                      f"{v.get('vram_mib','?')} | {v.get('gpu_util_pct','?')} |\n")
        else:
            w(f"Qwen3 test skipped or failed: {qwen3_results}\n")

        w("\n## Concurrent Workload (CPU OCR + GPU Ollama)\n\n")
        for k,v in concurrent_results.items():
            w(f"- **{k}**: {v}\n")

        w("\n## Recommended OCR Strategy\n\n")
        w("*To be filled after GT scoring is complete.*\n")
        w("*Edit the ground-truth files in `benchmark/ground_truth/` and re-run this script.*\n")

    print(f"\nReports written:")
    print(f"  {json_path}")
    print(f"  {md_path}")
    return json_path, md_path

# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    print("Phase 1 — OCR Benchmark")
    print("="*60)

    r_avail, r_total = ram_avail_mb()
    vram, gpu_util = gpu_vram()
    print(f"RAM: {r_avail:.0f}/{r_total:.0f} MB available")
    print(f"VRAM: {vram}/{4096} MiB  GPU util: {gpu_util}%")
    print(f"Invoices directory: {INV_DIR}")
    present = [f for f in os.listdir(INV_DIR) if f.endswith(".pdf")]
    print(f"Invoice files found: {len(present)}")
    print()

    # Initialise PaddleOCR models once (triggers any pending downloads)
    print("Pre-initialising PaddleOCR models...")
    get_paddle_ocr("en")
    get_paddle_ocr("ar")
    print("PaddleOCR ready\n")

    all_results = []
    for inv_name, tags, notes in INVOICES:
        r = benchmark_invoice(inv_name, tags, notes, RES_DIR)
        all_results.append(r)

    # Qwen3 inference test using text from the digital summary invoice
    print(f"\n{'='*60}")
    print("Qwen3:4B inference timing test")
    print("="*60)
    # Use pdfplumber text from inv_01 (the digital summary sheet)
    sample_text = ""
    try:
        with pdfplumber.open(os.path.join(INV_DIR, "inv_01_mixed_summary.pdf")) as pdf:
            sample_text = pdf.pages[0].extract_text(x_tolerance=1) or ""
    except Exception:
        pass
    if not sample_text:
        sample_text = "Invoice Number: OCT26000082  Total Amount: 4200.00  Tax: 630.00  Total with Tax: 4830.00"

    print(f"Sample text length: {len(sample_text)} chars")
    qwen3_results = test_qwen3_inference(sample_text)

    # Concurrent workload
    print(f"\n{'='*60}")
    print("Concurrent workload measurement")
    print("="*60)
    concurrent_results = test_concurrent_ocr_ollama(sample_text)

    # Write reports
    write_report(all_results, qwen3_results, concurrent_results)

    # Print ground-truth instruction
    print(f"\n{'='*60}")
    print("GROUND TRUTH INSTRUCTIONS")
    print("="*60)
    print(f"GT placeholder files created in: {GT_DIR}")
    print("Edit each .txt file — remove comment lines, paste correct text.")
    print("Then re-run this script to get CER/WER scores.")
    print("="*60)

if __name__ == "__main__":
    main()
