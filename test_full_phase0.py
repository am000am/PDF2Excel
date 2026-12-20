"""
Full Phase 0 measurement: Ollama context tests + PaddleOCR English/Arabic/Mixed.
Writes ai_config.json when complete.
"""
import os, sys, io, json, time, subprocess, platform, ctypes, traceback, urllib.request

# Force UTF-8 output on Windows so Arabic text doesn't crash print()
if hasattr(sys.stdout, 'buffer'):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'buffer'):
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# ── Memory helpers ──────────────────────────────────────────────────────────

def gpu_vram_mib():
    try:
        out = subprocess.check_output(
            ["nvidia-smi","--query-gpu=memory.used,memory.free,memory.total",
             "--format=csv,noheader,nounits"],
            stderr=subprocess.DEVNULL, timeout=10
        ).decode().strip().split("\n")[0]
        u,f,t = [int(x.strip()) for x in out.split(",")]
        return u,f,t
    except Exception:
        return None

def ram_mb():
    class M(ctypes.Structure):
        _fields_=[("dwLength",ctypes.c_ulong),("dwMemoryLoad",ctypes.c_ulong),
                  ("ullTotalPhys",ctypes.c_ulonglong),("ullAvailPhys",ctypes.c_ulonglong),
                  ("ullTotalPageFile",ctypes.c_ulonglong),("ullAvailPageFile",ctypes.c_ulonglong),
                  ("ullTotalVirtual",ctypes.c_ulonglong),("ullAvailVirtual",ctypes.c_ulonglong),
                  ("sullAvailExtendedVirtual",ctypes.c_ulonglong)]
    m=M(); m.dwLength=ctypes.sizeof(m)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return round(m.ullAvailPhys/1024**2,0), round(m.ullTotalPhys/1024**2,0)

def snap(label, results_list):
    v = gpu_vram_mib()
    r_avail, r_total = ram_mb()
    entry = {
        "label": label,
        "vram_used_mib": v[0] if v else None,
        "vram_free_mib": v[1] if v else None,
        "vram_total_mib": v[2] if v else None,
        "ram_avail_mb": r_avail,
        "ram_total_mb": r_total,
    }
    results_list.append(entry)
    print(f"  [{label}] VRAM {v[0] if v else 'N/A'}/{v[2] if v else 'N/A'} MiB  "
          f"RAM avail {r_avail:.0f}/{r_total:.0f} MB")
    return entry

# ── Ollama helpers ──────────────────────────────────────────────────────────

OLLAMA = "http://localhost:11434"

def ollama_ok():
    try:
        urllib.request.urlopen(OLLAMA, timeout=5); return True
    except: return False

def ollama_post(path, payload, timeout=360):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(OLLAMA+path, data=data,
                                  headers={"Content-Type":"application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode()

def build_prompt(tokens):
    base = ("You are an invoice extraction assistant. Extract fields as JSON.\n"
            "Fields: invoice_number, date, vendor, total, vat, currency\n\nINVOICE:\n")
    block = ("Invoice No: INV-2024-00147\nDate: 15-01-2024\n"
             "Vendor: Example Trading Co.\nSubtotal: 1500.00  VAT 15%: 225.00  Total: 1725.00 SAR\n\n")
    need = max(0, tokens*4 - len(base))
    return base + (block * (need//len(block)+1))[:need] + "\nReturn JSON only."

def ollama_generate(model, prompt, num_ctx, timeout=360):
    t0 = time.time()
    raw = ollama_post("/api/generate", {
        "model": model, "prompt": prompt, "stream": False,
        "options": {"num_ctx": num_ctx, "num_predict": 64, "temperature": 0}
    }, timeout)
    dt = round(time.time()-t0, 2)
    obj = json.loads(raw)
    return obj.get("response",""), dt

def ollama_unload(model):
    try: ollama_post("/api/generate", {"model":model,"keep_alive":0}, 30)
    except: pass
    time.sleep(4)

# ── Ollama tests ────────────────────────────────────────────────────────────

def test_ollama(model, results):
    print(f"\n{'='*55}\nOllama: {model}\n{'='*55}")
    mresult = {"model": model, "tests": [], "snapshots": [], "error": None}
    results["ollama"].append(mresult)

    models_resp = json.loads(urllib.request.urlopen(OLLAMA+"/api/tags",timeout=5).read())
    names = [m["name"] for m in models_resp.get("models",[])]
    if not any(model in n for n in names):
        print(f"  Not installed: {names}")
        mresult["error"] = "not_installed"
        return

    snap("before_load", mresult["snapshots"])
    v_base = gpu_vram_mib()
    r_base, _ = ram_mb()

    for label, tokens in [("512-token", 512), ("2048-token", 2048), ("4096-token", 4096)]:
        print(f"\n  Test: {label} (num_ctx={tokens})")
        prompt = build_prompt(tokens)
        print(f"  Prompt length: {len(prompt)} chars (~{len(prompt)//4} tokens)")
        try:
            resp, dt = ollama_generate(model, prompt, tokens)
            sv = snap(f"during_{tokens}", mresult["snapshots"])
            v_now = gpu_vram_mib()
            r_now, _ = ram_mb()

            vram_delta = (v_now[0]-v_base[0]) if v_base and v_now else None
            ram_delta  = round((r_base - r_now), 0) if r_base and r_now else None

            print(f"  Time: {dt}s  VRAM delta: {vram_delta} MiB  RAM delta: {ram_delta} MB")
            print(f"  Response: {repr(resp[:100])}")

            mresult["tests"].append({
                "num_ctx": tokens, "label": label,
                "vram_used_mib": v_now[0] if v_now else None,
                "vram_free_mib": v_now[1] if v_now else None,
                "vram_delta_mib": vram_delta,
                "ram_delta_mb": ram_delta,
                "time_s": dt,
                "response_ok": bool(resp.strip()),
                "response_snippet": resp[:120],
                "error": None
            })
        except Exception as e:
            print(f"  ERROR: {e}")
            mresult["tests"].append({"num_ctx":tokens,"label":label,"error":str(e)})

    print(f"\n  Unloading {model}...")
    ollama_unload(model)
    sv = snap("after_unload", mresult["snapshots"])
    if v_base and sv["vram_used_mib"]:
        print(f"  VRAM reclaimed: {v_base[0]-sv['vram_used_mib']} MiB")

# ── PaddleOCR tests ─────────────────────────────────────────────────────────

def test_paddleocr(results):
    print(f"\n{'='*55}\nPaddleOCR tests\n{'='*55}")
    pr = {"available": False, "device": "cpu", "tests": [], "error": None}
    results["paddleocr"] = pr

    try:
        import paddle
        pr["device"] = paddle.device.get_device()
        pr["compiled_with_cuda"] = paddle.is_compiled_with_cuda()
        pr["available"] = True
        print(f"  Paddle device: {pr['device']}  CUDA compiled: {pr['compiled_with_cuda']}")
    except Exception as e:
        pr["error"] = str(e); print(f"  Paddle import error: {e}"); return

    try:
        from paddleocr import PaddleOCR
        import numpy as np
        from PIL import Image, ImageDraw
    except Exception as e:
        pr["error"] = str(e); print(f"  PaddleOCR import error: {e}"); return

    use_gpu = pr["compiled_with_cuda"] and "gpu" in pr["device"]
    pr["use_gpu"] = use_gpu

    def make_img(text, w=600, h=70):
        img = Image.new("RGB", (w,h), "white")
        ImageDraw.Draw(img).text((10,20), text, fill="black")
        return np.array(img)

    test_cases = [
        ("english", "Invoice No: INV-2024-00147  Date: 15-01-2024  Total: 1725.00 SAR", "en"),
        ("arabic",  "رقم الفاتورة: INV-2024-00147  التاريخ: 15-01-2024  الإجمالي: 1725.00 ريال", "ar"),
        ("mixed",   "Invoice رقم الفاتورة No: INV-2024-00147  Total الإجمالي: 1725.00 SAR", "ar"),
    ]

    for lang_label, text, lang in test_cases:
        print(f"\n  [{lang_label}] '{text[:60]}'")
        v_bef = gpu_vram_mib(); r_bef,_ = ram_mb()
        t0 = time.time()
        try:
            ocr = PaddleOCR(use_angle_cls=False, lang=lang, use_gpu=use_gpu, show_log=False)
            img_arr = make_img(text)
            result = ocr.ocr(img_arr, cls=False)
            dt = round(time.time()-t0, 2)
            v_aft = gpu_vram_mib(); r_aft,_ = ram_mb()

            vram_d = (v_aft[0]-v_bef[0]) if v_bef and v_aft else None
            ram_d  = round((r_bef-r_aft),0) if r_bef and r_aft else None

            extracted = []
            if result and result[0]:
                for line in result[0]:
                    if line and len(line)>=2:
                        txt  = line[1][0] if isinstance(line[1],(list,tuple)) else str(line[1])
                        conf = float(line[1][1]) if isinstance(line[1],(list,tuple)) else 0.0
                        extracted.append({"text": txt, "confidence": round(conf,4)})

            # Verify GPU actually used
            gpu_confirmed = use_gpu and bool(vram_d and vram_d > 50)
            print(f"  Time: {dt}s  VRAM delta: {vram_d} MiB  RAM delta: {ram_d} MB")
            print(f"  GPU confirmed: {gpu_confirmed}")
            print(f"  Extracted: {extracted}")

            pr["tests"].append({
                "language": lang_label, "input": text,
                "extracted": extracted, "time_s": dt,
                "vram_delta_mib": vram_d, "ram_delta_mb": ram_d,
                "gpu_inference_confirmed": gpu_confirmed, "error": None
            })

            del ocr
            import gc; gc.collect()

        except Exception as e:
            dt = round(time.time()-t0,2)
            print(f"  ERROR ({dt}s): {e}")
            traceback.print_exc()
            pr["tests"].append({"language":lang_label,"input":text,"error":str(e),"time_s":dt})

    # Overall functional check
    pr["all_tests_passed"] = all(not t.get("error") and t.get("extracted") for t in pr["tests"])
    print(f"\n  All PaddleOCR tests passed: {pr['all_tests_passed']}")

# ── ai_config decision ───────────────────────────────────────────────────────

def make_config(results):
    v = gpu_vram_mib()
    cfg = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "platform": platform.platform(),
        "python_version": sys.version.split()[0],
        "gpu_total_vram_mib": v[2] if v else 0,
        "gpu_available": bool(v),
        "gpu_vram_cap_mib": 3800,
    }

    # Ollama model
    chosen_model, chosen_ctx, on_gpu = "qwen3:4b", 2048, False
    for mt in results.get("ollama",[]):
        if mt.get("error"): continue
        for t in mt.get("tests",[]):
            if t.get("error"): continue
            vram = t.get("vram_used_mib")
            ctx  = t["num_ctx"]
            fits = (vram is None) or (vram <= 3800)
            if fits and ctx >= chosen_ctx:
                chosen_model = mt["model"]
                chosen_ctx   = ctx
                on_gpu       = bool(vram and vram > 300)
            elif not fits and ctx == 512:
                # Even 512 too large → force CPU
                on_gpu = False; chosen_ctx = 512

    cfg.update({
        "ollama_model": chosen_model,
        "ollama_max_context_tokens": chosen_ctx,
        "ollama_use_gpu": on_gpu,
        "ollama_num_gpu": -1 if on_gpu else 0,
    })

    # OCR engine
    po = results.get("paddleocr",{})
    paddle_ok = po.get("available") and po.get("all_tests_passed")
    paddle_gpu = po.get("use_gpu") and po.get("gpu_execution_verified", po.get("use_gpu",False))

    cfg.update({
        "paddleocr_available": bool(po.get("available")),
        "paddleocr_functional": bool(paddle_ok),
        "paddleocr_use_gpu": bool(paddle_gpu),
        "ocr_primary_engine": "paddleocr" if paddle_ok else "tesseract",
        "ocr_fallback_engine": "tesseract",
        "gpu_serialization_required": bool(on_gpu and paddle_gpu),
    })

    if cfg["gpu_serialization_required"]:
        cfg["serialization_note"] = (
            "OCR and Ollama GPU inference are serialized: "
            "call paddle.device.cuda.empty_cache() before each Ollama call."
        )

    cfg["raw_measurements"] = results
    return cfg

# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    print("Phase 0 — Full hardware measurement")
    print("="*55)
    print(f"Python {sys.version.split()[0]}  |  {platform.platform()}")

    results = {"ollama": [], "paddleocr": {}, "snapshots": []}
    snap("global_baseline", results["snapshots"])
    r_av, r_tot = ram_mb()
    print(f"RAM: {r_tot:.0f} MB total, {r_av:.0f} MB available")

    # Ollama
    if not ollama_ok():
        exe = os.path.join(os.environ.get("LOCALAPPDATA",""),
                           "Programs","Ollama","ollama.exe")
        if os.path.exists(exe):
            subprocess.Popen([exe,"serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(8)
    if ollama_ok():
        test_ollama("qwen3:4b", results)
    else:
        print("Ollama not available"); results["ollama_error"] = "not_running"

    # PaddleOCR
    test_paddleocr(results)

    # Config
    print(f"\n{'='*55}\nWriting ai_config.json\n{'='*55}")
    cfg = make_config(results)
    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ai_config.json")
    with open(out_path,"w",encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2, default=str)

    print(f"\n{'='*55}")
    print("PHASE 0 SUMMARY")
    print(f"{'='*55}")
    v = gpu_vram_mib()
    print(f"  GPU VRAM total:          {v[2] if v else 'N/A'} MiB")
    print(f"  Ollama model:            {cfg['ollama_model']}")
    print(f"  Max context tokens:      {cfg['ollama_max_context_tokens']}")
    print(f"  Ollama on GPU:           {cfg['ollama_use_gpu']}")
    print(f"  OCR primary:             {cfg['ocr_primary_engine']}")
    print(f"  PaddleOCR functional:    {cfg['paddleocr_functional']}")
    print(f"  PaddleOCR on GPU:        {cfg['paddleocr_use_gpu']}")
    print(f"  GPU serialization:       {cfg['gpu_serialization_required']}")
    print(f"  Config written to:       {out_path}")
    print("="*55)

if __name__ == "__main__":
    main()
