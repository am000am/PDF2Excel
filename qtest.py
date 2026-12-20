import urllib.request, json, time

body = json.dumps({
    "model": "qwen3:4b",
    "prompt": "Reply with ONLY this exact JSON and nothing else: {\"status\": \"ok\"}",
    "stream": False,
    "options": {"num_ctx": 512, "num_predict": 50, "temperature": 0}
}).encode()

req = urllib.request.Request(
    "http://localhost:11434/api/generate",
    data=body, headers={"Content-Type":"application/json"}, method="POST"
)
t0 = time.time()
print("Sending request...")
with urllib.request.urlopen(req, timeout=120) as r:
    raw = r.read().decode()
print(f"Time: {time.time()-t0:.1f}s")
obj = json.loads(raw)
print(f"response: {repr(obj.get('response',''))}")
print(f"thinking: {repr(obj.get('thinking','')[:100])}")
print(f"done_reason: {obj.get('done_reason')}")
print(f"All keys: {list(obj.keys())}")
