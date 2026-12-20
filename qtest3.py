import urllib.request, json, time
# Qwen3 thinking mode: prefix prompt with /no_think to disable
body = json.dumps({
    "model":"qwen3:4b",
    "prompt":"/no_think\nReply ONLY with valid JSON, no explanation:\n{\"invoice_number\":\"INV-001\",\"date\":\"2024-01-15\"}",
    "stream":False,
    "options":{"num_ctx":512,"num_predict":200,"temperature":0}
}).encode()
req = urllib.request.Request("http://localhost:11434/api/generate",data=body,
    headers={"Content-Type":"application/json"},method="POST")
t0=time.time()
with urllib.request.urlopen(req,timeout=120) as r:
    raw=r.read().decode()
obj=json.loads(raw)
print(f"Time: {time.time()-t0:.1f}s")
print(f"response: {repr(obj.get('response','')[:200])}")
print(f"thinking: {repr(obj.get('thinking','')[:100])}")
print(f"done_reason: {obj.get('done_reason')}")