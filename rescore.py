import os, sys, io, re, json, unicodedata
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

def norm_text(t):
    if not t: return ""
    t = t.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    t = unicodedata.normalize("NFC", t)
    t = re.sub(r"[\u064B-\u065F\u0670]", "", t)
    t = re.sub(r"\s+", " ", t).strip().lower()
    return t

def cer(ref, hyp):
    r, h = list(norm_text(ref)), list(norm_text(hyp))
    if not r: return 1.0 if h else 0.0
    d = list(range(len(h)+1))
    for i, rc in enumerate(r):
        nd = [i+1]+[0]*len(h)
        for j, hc in enumerate(h):
            nd[j+1] = d[j] if rc==hc else 1+min(d[j],d[j+1],nd[j])
        d = nd
    return d[len(h)]/len(r)

def wer(ref, hyp):
    r, h = norm_text(ref).split(), norm_text(hyp).split()
    if not r: return 1.0 if h else 0.0
    d = list(range(len(h)+1))
    for i, rw in enumerate(r):
        nd = [i+1]+[0]*len(h)
        for j, hw in enumerate(h):
            nd[j+1] = d[j] if rw==hw else 1+min(d[j],d[j+1],nd[j])
        d = nd
    return d[len(h)]/len(r)

gt_dir = r"c:\Users\LENOVO\Desktop\PDF2Excel\benchmark\ground_truth"
res_dir = r"c:\Users\LENOVO\Desktop\PDF2Excel\benchmark\results"

test_cases = [
    ("inv_01_mixed_summary_p01", "GT from actual invoice"),
    ("inv_07_mixed_scanned_p01", "GT from actual invoice"),
]

for case, label in test_cases:
    gt_path = os.path.join(gt_dir, case+".txt")
    if not os.path.exists(gt_path): print(f"No GT: {case}"); continue
    gt = open(gt_path, encoding="utf-8").read().strip()
    gt = "\n".join(l for l in gt.split("\n") if not l.strip().startswith("#")).strip()
    
    print(f"\n{'='*55}")
    print(f"{case}  ({label})")
    print(f"GT: {len(gt)} chars")
    print(f"{'='*55}")
    
    for eng in ["tesseract","paddleocr_en","paddleocr_ar"]:
        rpath = os.path.join(res_dir, f"{case}_{eng}.txt")
        if not os.path.exists(rpath): continue
        hyp = open(rpath, encoding="utf-8").read().strip()
        c = cer(gt, hyp)
        w = wer(gt, hyp)
        chars = len(hyp)
        print(f"  {eng:20s}: CER={c:.3f}  WER={w:.3f}  ({chars} chars extracted)")