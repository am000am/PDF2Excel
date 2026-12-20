"""
Phase 0 — Hardware and model memory measurement tool.
Measures actual GPU/RAM consumption for Ollama (Qwen3:4b, Qwen2.5:3b)
and PaddleOCR at three context sizes, then writes ai_config.json.

Run with:  venv311\Scripts\python.exe measure_memory.py
"""
import os, sys, json, time, subprocess, platform, threading, traceback
import urllib.request, urllib.error
import ctypes

# ── helpers ────────────────────────────────────────────────────────────────

def mb(n): return round(n / 1024**2, 1)
def gb(n): return round(n / 1024**3, 2)

# ── GPU VRAM via nvidia-smi ─────────────────────────────────────────────────

def gpu_vram_mib():
    """Returns (used_MiB, free_MiB, total_MiB) or None."""
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used,memory.free,memory.total",
             "--format=csv,noheader,nounits"],
            stderr=subprocess.DEVNULL, timeout=10
        ).decode().strip().split("\n")[0]
        used, free, total = [int(x.strip()) for x in out.split(",")]
        return used, free, total
    except Exception:
        return None

def vram_snap(label):
    v = gpu_vram_mib()
    if v:
        print(f"  VRAM [{label}]: used={v[0]} MiB  free={v[1]} MiB  total={v[2]} MiB")
    else:
        print(f"  VRAM [{label}]: nvidia-smi not available")
    return v

# ── RAM ─────────────────────────────────────────────────────────────────────

def ram_available_mb():
    if platform.system() == "Windows":
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
        ms = MEMORYSTATUSEX()
        ms.dwLength = ctypes.sizeof(ms)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
        return mb(ms.ullAvailPhys), mb(ms.ullTotalPhys)
    return None, None

def ram_snap(label):
    avail, total = ram_available_mb()
    if avail is not None:
        used = total - avail
        print(f"  RAM  [{label}]: used={used:.0f} MB  avail={avail:.0f} MB  total={total:.0f} MB")
    return avail, total

# ── Ollama helpers ─────────────────────────────────────────────────────────

OLLAMA_BASE = "http://localhost:11434"

def ollama_running():
    try:
        urllib.request.urlopen(OLLAMA_BASE, timeout=5)
        return True
    except Exception:
        return False

def ollama_post(path, payload, timeout=120):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        OLLAMA_BASE + path, data=data,
        headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode()

def ollama_generate(model, prompt, num_ctx, timeout=300):
    """Single synchronous generation. Returns (response_text, duration_s) or raises."""
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {
            "num_ctx": num_ctx,
            "num_predict": 64,
            "temperature": 0,
        }
    }
    t0 = time.time()
    raw = ollama_post("/api/generate", payload, timeout=timeout)
    dt = time.time() - t0
    obj = json.loads(raw)
    return obj.get("response", ""), dt

def ollama_unload(model):
    """Ask Ollama to unload a model from memory."""
    try:
        payload = {"model": model, "keep_alive": 0}
        ollama_post("/api/generate", payload, timeout=30)
    except Exception:
        pass
    time.sleep(3)

def available_models():
    try:
        with urllib.request.urlopen(OLLAMA_BASE + "/api/tags", timeout=5) as r:
            return [m["name"] for m in json.loads(r.read())["models"]]
    except Exception:
        return []

# ── Ollama context-size tests ──────────────────────────────────────────────

def build_prompt(target_tokens):
    """Build a prompt that approximates target_tokens (rough: 1 token ≈ 4 chars)."""
    base = (
        "You are an invoice data extraction assistant. "
        "Extract the following fields from the invoice text below and return JSON.\n\n"
        "Fields: invoice_number, invoice_date, vendor_name, total_amount, vat_amount, currency\n\n"
        "Invoice text:\n"
    )
    # pad with realistic-looking invoice text
    filler = (
        "INVOICE\nInvoice No: INV-2024-00147\nDate: 15-01-2024\n"
        "Vendor: Example Trading Company\nAddress: 123 Business Street\n"
        "Item: Professional Services  Qty: 1  Price: 1500.00  VAT: 225.00\n"
        "Subtotal: 1500.00  VAT 15%: 225.00  Total: 1725.00 SAR\n\n"
    )
    chars_needed = max(0, target_tokens * 4 - len(base))
    padding = (filler * (chars_needed // len(filler) + 1))[:chars_needed]
    return base + padding + "\nReturn JSON only."

SHORT_PROMPT  = build_prompt(512)
MEDIUM_PROMPT = build_prompt(2048)
LONG_PROMPT   = build_prompt(4096)

def test_ollama_model(model_name, results):
    print(f"\n{'='*60}")
    print(f"Testing model: {model_name}")
    print(f"{'='*60}")

    model_results = {
        "model": model_name,
        "tests": [],
        "error": None
    }
    results["ollama_tests"].append(model_results)

    if model_name not in available_models():
        print(f"  Model {model_name} not installed — skipping.")
        model_results["error"] = "not_installed"
        return

    # Baseline before loading
    v_base = vram_snap("before load")
    r_avail_base, r_total = ram_snap("before load")

    test_cases = [
        ("512-token context",  SHORT_PROMPT,  512),
        ("2048-token context", MEDIUM_PROMPT, 2048),
        ("4096-token context", LONG_PROMPT,   4096),
    ]

    loaded = False
    for label, prompt, num_ctx in test_cases:
        print(f"\n  Test: {label} (num_ctx={num_ctx})")
        try:
            # Warm-up call loads the model for the first test
            response, duration = ollama_generate(model_name, prompt, num_ctx, timeout=360)
            v_after = vram_snap(f"during {label}")
            r_avail_after, _ = ram_snap(f"during {label}")

            vram_used = None
            if v_base and v_after:
                vram_used = v_after[0] - v_base[0]
                print(f"  VRAM delta (model load+inference): {vram_used} MiB")

            ram_used = None
            if r_avail_base is not None and r_avail_after is not None:
                ram_used = r_avail_base - r_avail_after
                print(f"  RAM delta: {ram_used:.0f} MB")

            ttft = round(duration, 2)
            print(f"  Time to response: {ttft}s")
            print(f"  Response snippet: {response[:80]!r}")

            loaded = True
            model_results["tests"].append({
                "num_ctx": num_ctx,
                "label": label,
                "vram_used_mib": vram_used,
                "vram_after_mib": v_after[0] if v_after else None,
                "vram_free_mib": v_after[1] if v_after else None,
                "vram_total_mib": v_after[2] if v_after else None,
                "ram_delta_mb": round(ram_used, 0) if ram_used else None,
                "time_to_response_s": ttft,
                "response_ok": bool(response.strip()),
                "error": None
            })

        except Exception as e:
            err = str(e)
            print(f"  ERROR: {err}")
            model_results["tests"].append({
                "num_ctx": num_ctx, "label": label,
                "error": err, "response_ok": False
            })

        # Keep model loaded between tests (don't unload between ctx sizes)
        # so VRAM delta is from baseline

    # Unload model before next
    print(f"\n  Unloading {model_name}...")
    ollama_unload(model_name)
    v_unloaded = vram_snap("after unload")
    if v_base and v_unloaded:
        reclaimed = v_base[0] - v_unloaded[0]
        print(f"  VRAM reclaimed after unload: {reclaimed} MiB")
    model_results["vram_after_unload_mib"] = v_unloaded[0] if v_unloaded else None

# ── PaddleOCR tests ────────────────────────────────────────────────────────

def test_paddleocr(results):
    print(f"\n{'='*60}")
    print("Testing PaddleOCR")
    print(f"{'='*60}")

    ocr_results = {"available": False, "device": None, "tests": [], "error": None}
    results["paddleocr"] = ocr_results

    try:
        import paddle
        device = paddle.device.get_device()
        compiled_cuda = paddle.is_compiled_with_cuda()
        ocr_results["paddle_device"] = device
        ocr_results["compiled_with_cuda"] = compiled_cuda
        print(f"  Paddle device: {device}")
        print(f"  Compiled with CUDA: {compiled_cuda}")
    except Exception as e:
        ocr_results["error"] = f"paddle import failed: {e}"
        print(f"  Paddle import error: {e}")
        return

    try:
        from paddleocr import PaddleOCR
        import numpy as np
        from PIL import Image, ImageDraw, ImageFont
    except Exception as e:
        ocr_results["error"] = f"paddleocr import failed: {e}"
        print(f"  PaddleOCR import error: {e}")
        return

    ocr_results["available"] = True
    use_gpu = compiled_cuda and "gpu" in device.lower()
    ocr_results["use_gpu"] = use_gpu
    print(f"  use_gpu={use_gpu}")

    def make_img(text, size=(400, 60), bg="white", fg="black"):
        img = Image.new("RGB", size, color=bg)
        draw = ImageDraw.Draw(img)
        draw.text((10, 15), text, fill=fg)
        return np.array(img)

    test_cases = [
        ("english",  "Invoice No: INV-2024-00147  Total: 1725.00 SAR",  "en"),
        ("arabic",   "رقم الفاتورة: INV-2024-00147  الإجمالي: 1725.00", "ar"),
        ("mixed",    "Invoice رقم الفاتورة INV-2024-00147 Date 15-01-2024 SAR", "ar"),  # ar model handles mixed
    ]

    for lang_label, text, lang in test_cases:
        print(f"\n  Test [{lang_label}]: '{text[:50]}'")
        v_before = gpu_vram_mib()
        r_before, _ = ram_available_mb()
        t0 = time.time()
        try:
            ocr = PaddleOCR(use_angle_cls=False, lang=lang,
                            use_gpu=use_gpu, show_log=False)
            img_arr = make_img(text)
            result = ocr.ocr(img_arr, cls=False)
            dt = round(time.time() - t0, 2)

            v_after = gpu_vram_mib()
            r_after, _ = ram_available_mb()
            vram_delta = (v_after[0] - v_before[0]) if v_before and v_after else None
            ram_delta = round((r_before - r_after), 0) if r_before and r_after else None

            extracted = []
            if result and result[0]:
                for line in result[0]:
                    if line and len(line) >= 2:
                        txt = line[1][0] if isinstance(line[1], (list, tuple)) else str(line[1])
                        conf = line[1][1] if isinstance(line[1], (list, tuple)) else 0.0
                        extracted.append((txt, round(float(conf), 3)))

            print(f"  Time: {dt}s  VRAM delta: {vram_delta} MiB  RAM delta: {ram_delta} MB")
            print(f"  Extracted: {extracted}")

            # Check if GPU is actually being used for inference
            gpu_active = False
            if use_gpu and v_before and v_after:
                gpu_active = (v_after[0] - v_before[0]) > 50  # >50 MiB delta means GPU loaded
            print(f"  GPU inference confirmed: {gpu_active}")

            ocr_results["tests"].append({
                "language": lang_label,
                "input_text": text,
                "extracted": extracted,
                "time_s": dt,
                "vram_delta_mib": vram_delta,
                "ram_delta_mb": ram_delta,
                "gpu_inference_confirmed": gpu_active,
                "error": None
            })

            # Clean up OCR object
            del ocr
            import gc; gc.collect()

        except Exception as e:
            dt = round(time.time() - t0, 2)
            err = traceback.format_exc()
            print(f"  ERROR after {dt}s: {e}")
            ocr_results["tests"].append({
                "language": lang_label, "input_text": text,
                "error": str(e), "time_s": dt
            })

    # GPU confirmed check: paddle running on actual GPU
    if use_gpu:
        print("\n  Verifying actual GPU execution (not just CUDA availability)...")
        try:
            import paddle
            paddle.device.set_device("gpu")
            x = paddle.ones([1000, 1000])
            y = paddle.matmul(x, x)
            v_check = gpu_vram_mib()
            if v_check and v_check[0] > 100:
                print(f"  GPU confirmed active: {v_check[0]} MiB used")
                ocr_results["gpu_execution_verified"] = True
            else:
                print("  GPU execution not confirmed by VRAM check")
                ocr_results["gpu_execution_verified"] = False
            del x, y
        except Exception as e:
            print(f"  GPU verification error: {e}")
            ocr_results["gpu_execution_verified"] = False
    else:
        ocr_results["gpu_execution_verified"] = False
        print("  Running on CPU — GPU execution verification not applicable")

# ── Decision logic → ai_config.json ────────────────────────────────────────

def make_ai_config(results):
    config = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "platform": platform.platform(),
        "python_version": sys.version,
    }

    # --- GPU baseline ---
    v = gpu_vram_mib()
    if v:
        config["gpu_total_vram_mib"] = v[2]
        config["gpu_vram_cap_mib"] = 3800
        config["gpu_available"] = True
    else:
        config["gpu_available"] = False
        config["gpu_total_vram_mib"] = 0

    # --- Ollama model selection ---
    chosen_model = None
    chosen_ctx = None
    ollama_on_gpu = False

    for mt in results.get("ollama_tests", []):
        model = mt["model"]
        if mt.get("error") == "not_installed":
            continue
        for t in mt.get("tests", []):
            if t.get("error"):
                continue
            vram = t.get("vram_after_mib")
            ctx = t["num_ctx"]
            if vram is None:
                # No VRAM data: treat as CPU-only scenario
                if chosen_model is None:
                    chosen_model = model
                    chosen_ctx = ctx
            else:
                if vram <= 3800:
                    if chosen_model is None or ctx > (chosen_ctx or 0):
                        chosen_model = model
                        chosen_ctx = ctx
                        ollama_on_gpu = (vram > 200)  # meaningful GPU allocation
                # If vram > 3800 for all contexts, pick smallest ctx that works
                elif chosen_model is None and t == mt["tests"][-1]:
                    chosen_model = model
                    chosen_ctx = 512
                    ollama_on_gpu = False

    if chosen_model is None:
        # Fallback: first model, smallest ctx, CPU
        all_models = [m["model"] for m in results.get("ollama_tests", [])
                      if m.get("error") != "not_installed"]
        chosen_model = all_models[0] if all_models else "qwen3:4b"
        chosen_ctx = 2048
        ollama_on_gpu = False

    config["ollama_model"] = chosen_model
    config["ollama_max_context_tokens"] = chosen_ctx
    config["ollama_use_gpu"] = ollama_on_gpu
    config["ollama_num_gpu"] = -1 if ollama_on_gpu else 0  # -1 = Ollama default (auto GPU layers)

    # --- OCR engine selection ---
    paddle_ok = results.get("paddleocr", {}).get("available", False)
    paddle_gpu = results.get("paddleocr", {}).get("use_gpu", False)
    paddle_gpu_verified = results.get("paddleocr", {}).get("gpu_execution_verified", False)

    all_pass = True
    if paddle_ok:
        for t in results.get("paddleocr", {}).get("tests", []):
            if t.get("error") or not t.get("extracted"):
                all_pass = False
                break

    config["paddleocr_available"] = paddle_ok
    config["paddleocr_functional"] = paddle_ok and all_pass
    config["paddleocr_use_gpu"] = paddle_gpu and paddle_gpu_verified
    config["paddleocr_gpu_verified"] = paddle_gpu_verified

    if paddle_ok and all_pass:
        config["ocr_primary_engine"] = "paddleocr"
        config["ocr_fallback_engine"] = "tesseract"
    else:
        config["ocr_primary_engine"] = "tesseract"
        config["ocr_fallback_engine"] = "tesseract"

    # --- Serialization strategy ---
    # Never run PaddleOCR GPU and Ollama GPU simultaneously
    if config["paddleocr_use_gpu"] and config["ollama_use_gpu"]:
        config["gpu_serialization_required"] = True
        config["serialization_note"] = (
            "PaddleOCR GPU and Ollama GPU must not run simultaneously. "
            "Batch processor will finish OCR and call paddle.device.cuda.empty_cache() before calling Ollama."
        )
    else:
        config["gpu_serialization_required"] = False

    return config

# ── Main ───────────────────────────────────────────────────────────────────

def main():
    print("Phase 0 — Memory and hardware measurement")
    print("=" * 60)
    print(f"Python: {sys.version}")
    print(f"Platform: {platform.platform()}")

    results = {"ollama_tests": [], "paddleocr": {}}

    # --- GPU baseline ---
    print("\n[1] GPU baseline")
    v = vram_snap("baseline")
    r_avail, r_total = ram_snap("baseline")
    if v:
        results["gpu_baseline"] = {"total_mib": v[2], "used_mib": v[0], "free_mib": v[1]}
        print(f"  GPU detected. Total VRAM: {v[2]} MiB ({gb(v[2]*1024**2)} GB)")
    else:
        results["gpu_baseline"] = None
        print("  No GPU detected or nvidia-smi not available.")
    if r_total:
        results["ram_total_mb"] = r_total
        print(f"  System RAM: {r_total:.0f} MB total, {r_avail:.0f} MB available")

    # --- Ollama ---
    print("\n[2] Ollama availability")
    if not ollama_running():
        print("  Ollama not running. Attempting to start...")
        ollama_path = os.path.join(os.environ.get("LOCALAPPDATA",""),
                                   "Programs", "Ollama", "ollama.exe")
        if os.path.exists(ollama_path):
            subprocess.Popen([ollama_path, "serve"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(8)
        if not ollama_running():
            print("  ERROR: Could not start Ollama. Skipping model tests.")
            results["ollama_error"] = "server_not_available"
        else:
            print("  Ollama started.")
    else:
        print("  Ollama already running.")

    if ollama_running():
        models = available_models()
        print(f"  Available models: {models}")
        results["ollama_available_models"] = models

        # Test Qwen3:4b
        test_ollama_model("qwen3:4b", results)

        # Test Qwen2.5:3b only if installed (don't pull automatically in this script)
        if any("qwen2.5:3b" in m for m in models):
            test_ollama_model("qwen2.5:3b", results)
        else:
            print("\n  qwen2.5:3b not installed — skipping (would be pulled only if qwen3:4b fails).")
            results["ollama_tests"].append({
                "model": "qwen2.5:3b", "error": "not_installed", "tests": []
            })

    # --- PaddleOCR ---
    print("\n[3] PaddleOCR")
    test_paddleocr(results)

    # --- Generate ai_config.json ---
    print(f"\n[4] Generating ai_config.json")
    config = make_ai_config(results)
    config["raw_measurements"] = results

    config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ai_config.json")
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2, default=str)
    print(f"  Written to: {config_path}")

    # --- Summary ---
    print(f"\n{'='*60}")
    print("SUMMARY")
    print(f"{'='*60}")
    print(f"  Ollama model:          {config['ollama_model']}")
    print(f"  Max context tokens:    {config['ollama_max_context_tokens']}")
    print(f"  Ollama GPU:            {config['ollama_use_gpu']}")
    print(f"  OCR primary engine:    {config['ocr_primary_engine']}")
    print(f"  PaddleOCR functional:  {config['paddleocr_functional']}")
    print(f"  PaddleOCR GPU:         {config['paddleocr_use_gpu']}")
    print(f"  GPU serialization:     {config['gpu_serialization_required']}")
    if v:
        print(f"  GPU VRAM total:        {v[2]} MiB")
    print(f"\n  ai_config.json written to: {config_path}")
    print("=" * 60)

if __name__ == "__main__":
    main()
