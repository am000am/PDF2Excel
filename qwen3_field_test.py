import urllib.request, json, time, re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

# Use the PaddleOCR English output from inv_01 (the summary sheet with real invoice data)
ocr_text = open(r"c:\Users\LENOVO\Desktop\PDF2Excel\benchmark\results\inv_01_mixed_summary_p01_paddleocr_en.txt", encoding="utf-8").read()
print(f"Input text ({len(ocr_text)} chars):\n{ocr_text[:300]}\n")

# Also test with inv_07 (mixed invoice with structured fields)
ocr_text2 = open(r"c:\Users\LENOVO\Desktop\PDF2Excel\benchmark\results\inv_07_mixed_scanned_p01_paddleocr_en.txt", encoding="utf-8").read()
print(f"Input2 ({len(ocr_text2)} chars):\n{ocr_text2[:300]}\n")

OLLAMA = "http://localhost:11434"

def extract(text, label):
    print(f"\n--- Qwen3 extraction: {label} ---")
    prompt = (
        "You are an invoice data extraction assistant. "
        "Extract the following fields from the invoice text. "
        "Return ONLY valid JSON. Use null for missing fields. No explanation.\n"
        "Fields: invoice_number, invoice_date, vendor_name, total_amount, vat_amount, currency\n\n"
        f"Invoice text:\n{text[:1500]}\n\nJSON:"
    )
    
    for num_predict in [800, 1500]:
        body = json.dumps({
            "model": "qwen3:4b",
            "prompt": prompt,
            "stream": False,
            "think": False,
            "options": {"num_ctx": 2048, "num_predict": num_predict, "temperature": 0}
        }).encode()
        req = urllib.request.Request(OLLAMA+"/api/generate", data=body,
            headers={"Content-Type":"application/json"}, method="POST")
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=240) as r:
            raw = r.read().decode()
        obj = json.loads(raw)
        dt = round(time.time()-t0, 1)
        resp = obj.get("response","")
        m = re.search(r'\{[^{}]*\}', resp, re.DOTALL)
        extracted = None
        if m:
            try: extracted = json.loads(m.group())
            except: pass
        print(f"  num_predict={num_predict}: {dt}s  done={obj.get('done_reason')}  "
              f"json={'OK: '+str(extracted) if extracted else 'NO ('+str(len(resp))+' chars)'}")

extract(ocr_text, "inv_01 summary sheet")
extract(ocr_text2, "inv_07 mixed SAIFM invoice")