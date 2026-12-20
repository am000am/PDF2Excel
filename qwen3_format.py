import urllib.request, json, time, re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

OLLAMA = "http://localhost:11434"
ocr_text = open(r"c:\Users\LENOVO\Desktop\PDF2Excel\benchmark\results\inv_07_mixed_scanned_p01_paddleocr_en.txt", encoding="utf-8").read()

# Try with format=json to force JSON output mode
body = json.dumps({
    "model": "qwen3:4b",
    "prompt": (
        "Extract from this invoice. Return ONLY JSON with keys: "
        "invoice_number, invoice_date, vendor_name, total_amount, vat_amount, currency.\n\n"
        f"Invoice text: {ocr_text[:800]}"
    ),
    "stream": False,
    "think": False,
    "format": "json",
    "options": {"num_ctx": 2048, "num_predict": 300, "temperature": 0}
}).encode()

req = urllib.request.Request(OLLAMA+"/api/generate", data=body,
    headers={"Content-Type":"application/json"}, method="POST")
t0=time.time()
print("Testing with format=json...", flush=True)
with urllib.request.urlopen(req, timeout=120) as r:
    raw = r.read().decode()
obj = json.loads(raw)
dt=round(time.time()-t0,1)
resp=obj.get("response","")
print(f"Time: {dt}s  done: {obj.get('done_reason')}  len: {len(resp)}")
print(f"Response: {resp[:500]}")
# Try parse
try:
    parsed = json.loads(resp)
    print(f"JSON OK: {parsed}")
except Exception as e:
    print(f"JSON parse error: {e}")