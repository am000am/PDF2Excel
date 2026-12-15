"""Local web app: run this (or PDF2Excel.exe) and the page opens in your browser. Nothing leaves your computer."""
import os, sys, io, json, time, uuid, base64, shutil, tempfile, threading, webbrowser, urllib.parse, subprocess, traceback
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pdfplumber
import engine, templates, ocr

if sys.stdout is None: sys.stdout = open(os.devnull, "w")
if sys.stderr is None: sys.stderr = open(os.devnull, "w")


def resource(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def data_dir():
    d = os.environ.get('PDF2EXCEL_DATA') or engine.app_dir()
    try:
        os.makedirs(os.path.join(d, "templates"), exist_ok=True)
        t = os.path.join(d, ".w"); open(t, "w").close(); os.remove(t)
        return d
    except Exception:
        d = os.path.join(os.path.expanduser("~"), "PDF2Excel")
        os.makedirs(d, exist_ok=True); return d


DATA = data_dir()
WORK = tempfile.mkdtemp(prefix="pdf2excel_")
OUT = os.path.join(os.path.expanduser("~"), "Documents", "PDF2Excel_output")
LAST_RUN = [None]     # folder of the last conversion
FILES = {}            # id -> dict(path,name,pages)
JOBS = {}             # id -> conversion progress
LAST_PING = [time.time()]
SEEN_PING = [False]
LOCK = threading.Lock()


def kind_label(k):
    return engine.KINDS.get(k, k).split(" (")[0]


def file_info(fid):
    return FILES[fid]


def open_folder(p):
    os.makedirs(p, exist_ok=True)
    if os.name == "nt": os.startfile(p)
    elif sys.platform == "darwin": subprocess.Popen(["open", p])
    else: subprocess.Popen(["xdg-open", p])


def is_scan_pdf(path):
    try:
        with pdfplumber.open(path) as pdf:
            return len(pdf.pages[0].chars) < 5
    except Exception:
        return False


def detect_file(path, deep=False):
    """deep=True also OCR-reads scanned PDFs to match your taught types (slow)."""
    if is_scan_pdf(path):
        if not ocr.available():
            return "generic", "Scanned PDF — OCR program not found"
        if deep:
            t = templates.detect_template(path, templates.load_all(DATA))
            if t: return "tpl:" + t["name"], "Your type: " + t["name"] + " (scan)"
            return "generic", "Scanned PDF — read with OCR as plain text"
        return "scan", "Scanned PDF — will be read with OCR (slow)"
    tpls = templates.load_all(DATA)
    t = templates.detect_template(path, tpls)
    if t: return "tpl:" + t["name"], "Your type: " + t["name"]
    k = engine.detect(path)
    return k, kind_label(k) + (" (plain text only — you can teach this PDF type)" if k == "generic" else "")


def render_page(path, n, resolution=130):
    with pdfplumber.open(path) as pdf:
        page = pdf.pages[n]
        if len(page.chars) < 5:                         # scan: show the page turned upright
            op = ocr.read_page(path, n)
            im = op.img.copy(); im.thumbnail((1200, 1700))
            buf = io.BytesIO(); im.save(buf, "PNG")
            return dict(width=op.width, height=op.height, pages=len(pdf.pages), rotated=op.rotation,
                        img="data:image/png;base64," + base64.b64encode(buf.getvalue()).decode())
        im = page.to_image(resolution=resolution).original.convert("RGB")
        buf = io.BytesIO(); im.save(buf, "PNG")
        return dict(width=float(page.width), height=float(page.height), pages=len(pdf.pages),
                    img="data:image/png;base64," + base64.b64encode(buf.getvalue()).decode())


# ------------------------------------------------------------------ conversion job (runs in its own thread)
def do_convert(j, job):
    global OUT
    if j.get("out"): OUT = j["out"]
    os.makedirs(OUT, exist_ok=True)
    run_dir, run_name = OUT, ""
    if j.get("subfolder", True):
        stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S"); run_name = stamp; k = 1
        while os.path.exists(os.path.join(OUT, run_name)):
            k += 1; run_name = f"{stamp}_{k}"
        run_dir = os.path.join(OUT, run_name)
        os.makedirs(run_dir)
    LAST_RUN[0] = run_dir

    log = job["log"]; say = log.append
    kind = j.get("kind", "auto"); add_src = bool(j.get("source_col"))
    tpls = {t["name"]: t for t in templates.load_all(DATA)}
    ids = j["ids"]; N = len(ids)
    job["total"] = max(1, 2 * N); job["done"] = 0
    ocr.HOOK[0] = lambda p, n: job.__setitem__("message", f"Reading scanned page {n + 1} of {os.path.basename(p)} (OCR, about 15 s per page)…")

    groups = []        # ordered list of (key, [paths])
    def add(key, p):
        for k, lst in groups:
            if k == key: lst.append(p); return
        groups.append((key, [p]))

    # step 1: find out what kind of PDF each file is
    for i, fid in enumerate(ids, 1):
        f = FILES[fid]
        job["message"] = f"Checking file {i} of {N}: {f['name']}"
        k = detect_file(f["path"], deep=True)[0] if kind == "auto" else kind
        add(k, f["path"])
        job["done"] += 1

    # step 2: read and write
    outs = []
    for key, paths in groups:
        if key.startswith("tpl:"):
            t = tpls.get(key[4:])
            if not t:
                say(f"!! type '{key[4:]}' not found"); job["done"] += len(paths); continue
            results = []
            for p in paths:
                name = os.path.basename(p)
                job["message"] = f"Reading {name}"
                try:
                    fl = {}
                    doc, rows = templates.extract(p, t, fl)
                    results.append((name, doc, rows, fl))
                    say(f"OK {name}  [{t['name']}]  {len(rows)} table rows" if rows else f"OK {name}  [{t['name']}]")
                    nflag = len(fl.get("doc", {})) + sum(len(r) for r in fl.get("rows", []))
                    if nflag:
                        say(f"   CHECK: {nflag} value(s) in {name} were hard to read - they are yellow in the Excel file")
                except Exception as e:
                    say(f"!! {name}: {e}")
                job["done"] += 1
            job["message"] = "Writing Excel & JSON files…"
            if results: outs.extend(templates.write_workbook(t, results, run_dir, add_src))
        else:
            if key == "generic" and kind == "auto":
                say("NOTE: some PDFs are of an unknown type — saved as plain text. Use the 'Teach a new PDF' tab to teach this type.")
            job["message"] = f"Converting {len(paths)} file(s) as: {kind_label(key)}"
            base = job["done"]
            outs.extend(engine.convert(paths, key, run_dir, say, lambda i, t, b=base: job.__setitem__("done", b + i)))
            job["done"] = base + len(paths)

    job["done"] = job["total"]
    q = urllib.parse.quote
    return {"log": log, "out": run_dir,
            "outputs": [{"name": os.path.basename(o),
                         "url": "/out?run=" + q(run_name) + "&name=" + q(os.path.basename(o))} for o in outs]}


def run_job(job, j):
    try:
        job["result"] = do_convert(j, job)
        job["status"] = "done"
    except Exception as e:
        traceback.print_exc()
        job["error"] = str(e); job["status"] = "error"
    finally:
        ocr.HOOK[0] = None
        ocr._CACHE.clear()          # free the memory of the scanned pages


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send_json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def jbody(self):
        return json.loads(self.body().decode("utf-8") or "{}")

    def do_GET(self):
        u = urllib.parse.urlparse(self.path); q = urllib.parse.parse_qs(u.query)
        try:
            if u.path == "/":
                b = open(resource("ui.html"), "rb").read()
                self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
            elif u.path == "/api/ping":
                LAST_PING[0] = time.time(); SEEN_PING[0] = True; self.send_json({"ok": True})
            elif u.path == "/api/info":
                self.send_json({"out": OUT, "kinds": {k: v for k, v in engine.KINDS.items()},
                                "templates": [t["name"] for t in templates.load_all(DATA)], "data": DATA})
            elif u.path == "/api/templates":
                self.send_json(templates.load_all(DATA))
            elif u.path == "/api/page":
                f = file_info(q["id"][0]); n = int(q.get("n", ["1"])[0]) - 1
                self.send_json(render_page(f["path"], n))
            elif u.path == "/api/progress":
                LAST_PING[0] = time.time(); SEEN_PING[0] = True
                job = JOBS.get(q["id"][0])
                if not job: raise ValueError("job not found")
                r = {k: job.get(k) for k in ("status", "done", "total", "message", "error", "result")}
                r["log"] = list(job["log"])
                self.send_json(r)
            elif u.path == "/out":
                name = os.path.basename(q["name"][0]); run = os.path.basename(q.get("run", [""])[0])
                p = os.path.join(OUT, run, name)
                b = open(p, "rb").read()
                self.send_response(200)
                ct = "application/json; charset=utf-8" if name.endswith(".json") else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                self.send_header("Content-Type", ct)
                self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(name))
                self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
            else:
                self.send_error(404)
        except Exception as e:
            self.send_json({"error": str(e)}, 500)

    def do_POST(self):
        global OUT
        u = urllib.parse.urlparse(self.path)
        try:
            if u.path == "/api/upload":
                name = urllib.parse.unquote(self.headers.get("X-Filename", "file.pdf"))
                fid = uuid.uuid4().hex[:10]; d = os.path.join(WORK, fid); os.makedirs(d)
                p = os.path.join(d, os.path.basename(name)); open(p, "wb").write(self.body())
                with pdfplumber.open(p) as pdf: pages = len(pdf.pages)
                kind, label = detect_file(p)
                FILES[fid] = dict(path=p, name=os.path.basename(name), pages=pages)
                self.send_json(dict(id=fid, name=FILES[fid]["name"], pages=pages, kind=kind, label=label))
            elif u.path == "/api/extract":
                j = self.jbody(); f = file_info(j["id"])
                with templates.Doc(f["path"]) as d:
                    txt = templates.text_in_rect(d.page(j["page"] - 1), j["rect"])
                    th = templates.crop_thumb(f["path"], j["page"] - 1, j["rect"]) if j.get("thumb") else None
                    tb = templates.ident_bbox(d.page(j["page"] - 1), j["rect"], txt)
                self.send_json({"text": txt, "thumb": th, "tb": tb})
            elif u.path == "/api/test":
                j = self.jbody(); f = file_info(j["id"])
                fl = {}
                doc, rows = templates.extract(f["path"], j["template"], fl)
                fmt = lambda v: v.strftime("%d-%m-%Y") if hasattr(v, "strftime") else v
                self.send_json({"doc": {k: fmt(v) for k, v in doc.items()}, "rows": [[fmt(v) for v in r] for r in rows[:60]], "nrows": len(rows),
                                "doubt_doc": list(fl.get("doc", {})),
                                "doubt_rows": [sorted(int(k) for k in r) for r in fl.get("rows", [])[:60]]})
            elif u.path == "/api/templates":
                j = self.jbody(); old = j.pop("old_name", None); sid = j.pop("sample_id", None)
                templates.save(DATA, j)
                sp = templates.sample_path(DATA, j["name"])
                if sid and sid in FILES:
                    shutil.copyfile(FILES[sid]["path"], sp)
                    try:
                        j["ref"] = templates.reference_origins(sp, j); templates.save(DATA, j)
                    except Exception:
                        pass
                if old and templates.safe_name(old) != templates.safe_name(j["name"]):
                    oldsp = templates.sample_path(DATA, old)
                    if not os.path.exists(sp) and os.path.exists(oldsp): shutil.copyfile(oldsp, sp)
                    templates.delete(DATA, old)
                self.send_json({"ok": True, "name": j["name"]})
            elif u.path == "/api/templates/open":
                name = self.jbody()["name"]
                tpl = next((t for t in templates.load_all(DATA) if t["name"] == name), None)
                if not tpl: raise ValueError("type not found")
                sp = templates.sample_path(DATA, name); info = None
                if os.path.exists(sp):
                    fid = uuid.uuid4().hex[:10]; d = os.path.join(WORK, fid); os.makedirs(d)
                    p = os.path.join(d, os.path.basename(sp).replace(".sample.pdf", ".pdf")); shutil.copyfile(sp, p)
                    with pdfplumber.open(p) as pdf: pages = len(pdf.pages)
                    FILES[fid] = dict(path=p, name=os.path.basename(p), pages=pages)
                    info = dict(id=fid, name=FILES[fid]["name"], pages=pages)
                self.send_json({"template": tpl, "file": info})
            elif u.path == "/api/templates/delete":
                templates.delete(DATA, self.jbody()["name"]); self.send_json({"ok": True})
            elif u.path == "/api/templates/export":
                j = self.jbody(); os.makedirs(OUT, exist_ok=True)
                name = templates.safe_name(j["name"]) + ".json"
                json.dump(j, open(os.path.join(OUT, name), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                self.send_json({"url": "/out?name=" + urllib.parse.quote(name)})
            elif u.path == "/api/convert":
                j = self.jbody()
                if any(x["status"] == "running" for x in JOBS.values()):
                    raise ValueError("A conversion is already running. Please wait for it to finish.")
                jid = uuid.uuid4().hex[:10]
                job = dict(status="running", done=0, total=1, message="Starting…", log=[], result=None, error=None)
                JOBS[jid] = job
                threading.Thread(target=run_job, args=(job, j), daemon=True).start()
                self.send_json({"job": jid})
            elif u.path == "/api/open_folder":
                open_folder(LAST_RUN[0] or OUT); self.send_json({"ok": True})
            elif u.path == "/api/quit":
                self.send_json({"ok": True}); threading.Thread(target=shutdown, daemon=True).start()
            else:
                self.send_error(404)
        except Exception as e:
            traceback.print_exc()
            self.send_json({"error": str(e)}, 500)


SERVER = [None]


def shutdown():
    time.sleep(0.3)
    try: SERVER[0].shutdown()
    except Exception: pass


def watchdog():
    while True:
        time.sleep(5)
        if SEEN_PING[0] and time.time() - LAST_PING[0] > 600:      # 10 minutes without the page being open
            shutdown(); return


def main(port=0, open_browser=True):
    srv = ThreadingHTTPServer(("127.0.0.1", port), H); SERVER[0] = srv
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print("PDF to Excel is running at", url)
    threading.Thread(target=watchdog, daemon=True).start()
    if open_browser: webbrowser.open(url)
    try: srv.serve_forever()
    finally:
        shutil.rmtree(WORK, ignore_errors=True)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=0); ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(); main(a.port, not a.no_browser)