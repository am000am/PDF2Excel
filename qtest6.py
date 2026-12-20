import urllib.request, json, time

body = json.dumps({
    "model":"qwen3:4b",
    "prompt":"Extract from this invoice and return ONLY valid JSON with keys invoice_number and total. No explanation.\n\nInvoice No: INV-2024-00147  Total Amount: 1725.00 SAR",
    "stream":False,
    "think":False,
    "options":{"num_ctx":1024,"num_predict":1500,"temperature":0}
}).encode()

req = urllib.request.Request("http://localhost:11434/api/generate",data=body,
    headers={"Content-Type":"application/json"},method="POST")
t0=time.time()
with urllib.request.urlopen(req,timeout=240) as r:
    raw=r.read().decode()
obj=json.loads(raw)
dt=round(time.time()-t0,1)
resp=obj.get("response","")
print(f"Time: {dt}s  done_reason: {obj.get('done_reason')}")
print(f"Response length: {len(resp)} chars")
print(f"Last 500 chars:\n{repr(resp[-500:])}")
import re
m = re.search(r'\{[^{}]+\}', resp, re.DOTALL)
if m:
    try:
        parsed = json.loads(m.group())
        print(f"SUCCESS - Parsed JSON: {parsed}")
    except Exception as e:
        print(f"JSON parse failed: {e}")
else:
    print("No JSON found in response")