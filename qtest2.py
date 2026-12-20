import urllib.request, json, time, sys
body = json.dumps({"model":"qwen3:4b","prompt":"Reply ONLY: {\"status\":\"ok\"}","stream":False,"options":{"num_ctx":512,"num_predict":50,"temperature":0}}).encode()
req = urllib.request.Request("http://localhost:11434/api/generate",data=body,headers={"Content-Type":"application/json"},method="POST")
t0=time.time()
print("Sending...",flush=True)
with urllib.request.urlopen(req,timeout=120) as r:
    raw=r.read().decode()
dt=round(time.time()-t0,1)
obj=json.loads(raw)
print(f"Time: {dt}s",flush=True)
print(f"response: {repr(obj.get('response',''))}",flush=True)
print(f"thinking_len: {len(obj.get('thinking',''))}",flush=True)
print(f"done_reason: {obj.get('done_reason')}",flush=True)