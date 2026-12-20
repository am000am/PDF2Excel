import urllib.request, json, time

# Qwen3 thinking: use think=false in Ollama API (supported from Ollama 0.6.5+)
body = json.dumps({
    "model":"qwen3:4b",
    "prompt":"Extract from this text and return ONLY JSON with keys invoice_number and total:\nText: Invoice No: INV-2024-00147  Total Amount: 1725.00 SAR",
    "stream":False,
    "think":False,
    "options":{"num_ctx":512,"num_predict":150,"temperature":0}
}).encode()

req = urllib.request.Request("http://localhost:11434/api/generate",data=body,
    headers={"Content-Type":"application/json"},method="POST")
t0=time.time()
print("Testing think=False...",flush=True)
with urllib.request.urlopen(req,timeout=120) as r:
    raw=r.read().decode()
obj=json.loads(raw)
print(f"Time: {time.time()-t0:.1f}s")
print(f"response: {repr(obj.get('response','')[:300])}")
print(f"thinking len: {len(obj.get('thinking',''))}")
print(f"done_reason: {obj.get('done_reason')}")