import urllib.request, json, time

body = json.dumps({
    "model":"qwen3:4b",
    "prompt":"Extract from this invoice text. Return ONLY a JSON object with exactly these keys: invoice_number, total. No explanation, no markdown.\n\nInvoice No: INV-2024-00147  Total Amount: 1725.00 SAR",
    "stream":False,
    "think":False,
    "options":{"num_ctx":1024,"num_predict":400,"temperature":0,"stop":["```","\n\n\n"]}
}).encode()

req = urllib.request.Request("http://localhost:11434/api/generate",data=body,
    headers={"Content-Type":"application/json"},method="POST")
t0=time.time()
print("Testing with num_predict=400...",flush=True)
with urllib.request.urlopen(req,timeout=180) as r:
    raw=r.read().decode()
obj=json.loads(raw)
dt=round(time.time()-t0,1)
resp=obj.get("response","")
print(f"Time: {dt}s  done_reason: {obj.get('done_reason')}")
print(f"response:\n{resp}")
# Try to parse JSON from response
import re
m = re.search(r'\{[^{}]+\}', resp, re.DOTALL)
if m:
    try:
        parsed = json.loads(m.group())
        print(f"Parsed JSON: {parsed}")
    except: print("JSON parse failed")