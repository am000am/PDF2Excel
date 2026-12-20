"""
Phase 2 — Qwen3:4B extraction validation.
Tests structured prompts, field disambiguation, evidence requirements,
and measures extraction accuracy on real invoice texts.
No application files modified.
"""
import os, sys, io, json, time, re, urllib.request
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

BASE     = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RES_DIR  = os.path.join(BASE, "benchmark", "results")
OUT_DIR  = os.path.join(BASE, "phase2", "qwen3_validation")
OLLAMA   = "http://localhost:11434"


def ollama_ok():
    try: urllib.request.urlopen(OLLAMA, timeout=4); return True
    except: return False


def call_ollama(prompt, num_predict=300, num_ctx=2048, model="qwen3:4b"):
    body = json.dumps({
        "model": model,
        "prompt": prompt,
        "stream": False,
        "think": False,
        "format": "json",
        "options": {"num_ctx": num_ctx, "num_predict": num_predict, "temperature": 0}
    }).encode()
    req = urllib.request.Request(OLLAMA+"/api/generate", data=body,
                                  headers={"Content-Type":"application/json"}, method="POST")
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=180) as r:
        raw = r.read().decode()
    dt = round(time.time()-t0, 1)
    obj = json.loads(raw)
    resp = obj.get("response", "")
    done = obj.get("done_reason","?")
    # Try to parse as JSON
    parsed = None
    try:
        parsed = json.loads(resp)
    except Exception:
        # Try to find JSON object in response
        m = re.search(r'\{.*\}', resp, re.DOTALL)
        if m:
            try: parsed = json.loads(m.group())
            except: pass
    return parsed, resp, dt, done


# ── Ground truth for validation ───────────────────────────────────────────────

GROUND_TRUTH = {
    "inv_07": {
        "invoice_number": "SAIFM12601063",
        "invoice_date": "22/11/2026",
        "vendor_name": None,          # not clearly present in text
        "total_amount": "47.00",
        "vat_amount": "7.05",
        "total_with_vat": "54.05",
        "currency": "SAR",
        "vat_rate": "15%",
        "cr_number": "2050006678",
    },
    "inv_01": {
        # summary sheet — multiple invoice numbers, all amounts 4200/630/4830 or 5000/750/5750
        "first_invoice_number": "OCT26000082",
        "last_invoice_number": "SAIFM12601063",
        "sample_total_amount": "4,200.00",
        "sample_vat_amount": "630.00",
        "currency": None,              # not present in this invoice
    }
}


# ── Prompts ───────────────────────────────────────────────────────────────────

def prompt_v1_basic(text):
    """Original basic prompt — baseline."""
    return (
        "Extract from this invoice. Return ONLY JSON with keys: "
        "invoice_number, invoice_date, vendor_name, total_amount, vat_amount, currency.\n\n"
        f"Invoice text: {text[:800]}"
    )

def prompt_v2_structured(text):
    """Structured prompt with field descriptions to prevent confusion."""
    return (
        "You are an invoice data extraction assistant.\n\n"
        "Extract ONLY these specific fields from the invoice text below.\n"
        "Return a JSON object. Use null for any field not found.\n\n"
        "Field definitions:\n"
        "- invoice_number: The invoice reference code (e.g. SAIFM12601063). "
        "NOT the CR number, VAT number, or customer code.\n"
        "- invoice_date: The date the invoice was issued (not printed date).\n"
        "- vendor_name: The name of the company issuing the invoice.\n"
        "- total_amount: The net amount before tax (subtotal).\n"
        "- vat_amount: The VAT or tax amount specifically (not total).\n"
        "- total_with_vat: The final total including VAT.\n"
        "- currency: The currency code (SAR, USD, EUR, etc.).\n\n"
        f"Invoice text:\n{text[:1200]}\n\n"
        "Return JSON only."
    )

def prompt_v3_with_evidence(text):
    """Requires the model to include source evidence per field."""
    return (
        "You are an invoice data extraction assistant.\n\n"
        "For each field below, return:\n"
        "  - value: the extracted value (null if not found)\n"
        "  - evidence: the exact text snippet that supports this value\n"
        "  - confidence: high / medium / low\n\n"
        "Fields: invoice_number, invoice_date, total_amount, vat_amount, total_with_vat, currency\n\n"
        "Rules:\n"
        "- invoice_number is an alphanumeric code like 'SAIFM12601063'. "
        "It is NOT a CR number (starts with digits only) or a VAT number.\n"
        "- total_amount is the amount BEFORE tax.\n"
        "- vat_amount is the tax portion ONLY.\n"
        "- Do not invent values. Return null if unsure.\n\n"
        f"Invoice text:\n{text[:1500]}\n\n"
        "Return a single JSON object with one key per field."
    )

def prompt_v4_arabic_aware(text):
    """Bilingual prompt for Arabic/mixed invoices."""
    return (
        "أنت مساعد استخراج بيانات الفواتير. / You are an invoice data extraction assistant.\n\n"
        "Extract these fields from the Arabic/English invoice text below.\n"
        "Arabic labels: رقم الفاتورة=invoice_number, التاريخ=date, الإجمالي=total, "
        "ضريبة القيمة المضافة=vat_amount, العملة=currency\n\n"
        "Return JSON only. Use null for missing fields.\n"
        "Fields: invoice_number, invoice_date, total_amount, vat_amount, total_with_vat, currency\n\n"
        f"Invoice text:\n{text[:1500]}"
    )

PROMPTS = {
    "v1_basic": prompt_v1_basic,
    "v2_structured": prompt_v2_structured,
    "v3_with_evidence": prompt_v3_with_evidence,
    "v4_arabic_aware": prompt_v4_arabic_aware,
}


# ── Scoring ───────────────────────────────────────────────────────────────────

def score_extraction(extracted, gt):
    """
    Score one extraction result against ground truth.
    Returns per-field accuracy and overall score.
    """
    if not extracted or not isinstance(extracted, dict):
        return {"total_fields": len(gt), "correct": 0, "per_field": {}}
    correct = 0
    per_field = {}
    for field, expected in gt.items():
        if expected is None:
            per_field[field] = {"expected": None, "got": extracted.get(field), "match": "skip"}
            continue
        got = extracted.get(field) or extracted.get(field.replace("_",""))
        if got is None:
            # Try nested evidence structure
            nested = extracted.get(field, {})
            if isinstance(nested, dict):
                got = nested.get("value")
        got_str = str(got).strip() if got is not None else None
        exp_str = str(expected).strip()
        # Normalise for comparison
        norm_got = re.sub(r'[,\s]','', got_str.lower()) if got_str else ""
        norm_exp = re.sub(r'[,\s]','', exp_str.lower())
        match = norm_got == norm_exp
        if match:
            correct += 1
        per_field[field] = {"expected": expected, "got": got_str, "match": match}
    scoreable = sum(1 for v in gt.values() if v is not None)
    return {
        "total_fields": scoreable,
        "correct": correct,
        "accuracy": round(correct/max(1,scoreable)*100, 1),
        "per_field": per_field
    }


# ── GPU monitoring ────────────────────────────────────────────────────────────

def snap_gpu():
    try:
        import subprocess
        out = subprocess.check_output(
            ["nvidia-smi","--query-gpu=memory.used,utilization.gpu",
             "--format=csv,noheader,nounits"], stderr=subprocess.DEVNULL, timeout=5
        ).decode().strip().split(",")
        return int(out[0].strip()), int(out[1].strip())
    except: return None, None


# ── Main test runner ──────────────────────────────────────────────────────────

def run_validation():
    if not ollama_ok():
        print("ERROR: Ollama not running. Start it first.")
        return

    # Load OCR texts
    texts = {}
    for key, fname_stem in [("inv_07","inv_07_mixed_scanned_p01_paddleocr_en"),
                              ("inv_01","inv_01_mixed_summary_p01_paddleocr_en")]:
        p = os.path.join(RES_DIR, fname_stem+".txt")
        if os.path.exists(p):
            texts[key] = open(p, encoding="utf-8").read().strip()
        else:
            texts[key] = ""
    
    all_results = {}

    for inv_key, ocr_text in texts.items():
        if not ocr_text:
            print(f"  Skipping {inv_key} — no OCR text found")
            continue
        gt = GROUND_TRUTH.get(inv_key, {})
        print(f"\n{'='*55}")
        print(f"Invoice: {inv_key} ({len(ocr_text)} chars OCR text)")
        print(f"{'='*55}")

        inv_results = {}

        for prompt_name, prompt_fn in PROMPTS.items():
            print(f"\n  Prompt: {prompt_name}")
            prompt = prompt_fn(ocr_text)
            prompt_tokens_est = len(prompt) // 4

            # Run 2 trials for consistency
            trial_results = []
            for trial in range(2):
                vr_before, gu_before = snap_gpu()
                try:
                    parsed, raw_resp, dt, done = call_ollama(prompt, num_predict=400, num_ctx=2048)
                except Exception as e:
                    print(f"    trial {trial+1}: ERROR {e}")
                    trial_results.append({"error": str(e)})
                    continue
                vr_after, gu_after = snap_gpu()

                score = score_extraction(parsed, gt)
                consistency = "—"
                if trial_results and not trial_results[-1].get("error"):
                    # Compare with previous trial
                    prev = trial_results[-1].get("parsed",{}) or {}
                    curr = parsed or {}
                    matches = sum(1 for k in set(list(prev)+list(curr))
                                  if str(prev.get(k,"")) == str(curr.get(k,"")))
                    consistency = f"{matches}/{len(set(list(prev)+list(curr)))}"

                result = {
                    "trial": trial+1,
                    "time_s": dt,
                    "done_reason": done,
                    "prompt_tokens_est": prompt_tokens_est,
                    "parsed": parsed,
                    "raw_response_chars": len(raw_resp),
                    "vram_mib": vr_after,
                    "gpu_util_pct": gu_after,
                    "score": score,
                    "inter_trial_consistency": consistency,
                }
                trial_results.append(result)

                acc = score.get("accuracy","?")
                cf = score.get("correct","?")
                tf = score.get("total_fields","?")
                print(f"    trial {trial+1}: {dt}s  done={done}  "
                      f"acc={acc}% ({cf}/{tf})  "
                      f"vram={vr_after}MiB  gpu={gu_after}%")
                if parsed:
                    for k,v in list((parsed or {}).items())[:6]:
                        print(f"      {k}: {v}")

            inv_results[prompt_name] = trial_results

        all_results[inv_key] = inv_results

    # Write JSON report
    report = {
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "model": "qwen3:4b",
        "settings": {"format":"json","think":False,"num_predict":400,"num_ctx":2048},
        "results": all_results,
        "ground_truth": GROUND_TRUTH
    }
    report_path = os.path.join(OUT_DIR, "qwen3_validation_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, default=str)

    # Print summary table
    print(f"\n{'='*55}")
    print("SUMMARY — Accuracy by Prompt Version")
    print(f"{'='*55}")
    print(f"{'Invoice':10s} {'Prompt':20s} {'Trial':6s} {'Accuracy':10s} {'Time':7s} {'Invoice#':15s} {'VAT amt':10s}")
    print("-"*80)
    for inv_key, prs in all_results.items():
        gt = GROUND_TRUTH.get(inv_key,{})
        for pname, trials in prs.items():
            for trial in trials:
                if trial.get("error"): continue
                sc = trial.get("score",{})
                p = trial.get("parsed",{}) or {}
                inv_num = p.get("invoice_number","—")
                vat_a   = p.get("vat_amount","—")
                nested_inv = p.get("invoice_number",{})
                if isinstance(nested_inv, dict): inv_num = nested_inv.get("value","—")
                nested_vat = p.get("vat_amount",{})
                if isinstance(nested_vat, dict): vat_a = nested_vat.get("value","—")
                print(f"{inv_key:10s} {pname:20s} {trial['trial']:6d} "
                      f"{str(sc.get('accuracy','?'))+'%':10s} {trial['time_s']:7.1f}s "
                      f"{str(inv_num)[:15]:15s} {str(vat_a)[:10]:10s}")

    print(f"\nReport: {report_path}")


if __name__ == "__main__":
    run_validation()
