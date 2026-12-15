"""Teachable templates: the user marks areas on a sample PDF; this module reads those areas from other PDFs."""
import os, re, json
from datetime import datetime

import pdfplumber
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.comments import Comment
import difflib
from engine import fix_arabic
import ocr

NAVY = PatternFill("solid", fgColor="1F5F7A")
BAND = PatternFill("solid", fgColor="E8F0F4")
THIN = Side(style="thin", color="BBBBBB")
BOX = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
MONEY = "#,##0.00;-#,##0.00"
YELLOW = PatternFill("solid", fgColor="FFEB84")
def _mark(cell):
    cell.fill = YELLOW
    cell.comment = Comment("Uncertain reading - please check this value against the PDF.", "PDF2Excel")
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def clean(t):
    return re.sub(r"\s+", " ", (t or "").replace("\x00", "")).strip()


def norm(t):
    return re.sub(r"\s+", "", t or "").lower()


def is_scan(page):
    return len(page.chars) < 5


class Doc:
    """Opens a PDF; page(i) gives a normal page, or an OCR page (upright, words read) when the PDF is a scan."""
    def __init__(self, path):
        self.path = path; self.pdf = pdfplumber.open(path); self.n = len(self.pdf.pages)
    def page(self, i):
        pg = self.pdf.pages[i]
        return ocr.read_page(self.path, i) if is_scan(pg) else pg
    def __enter__(self): return self
    def __exit__(self, *a): self.pdf.close()


def _chars_in(page, x0, y0, x1, y1):
    def keep(o):
        if o.get("object_type") != "char":
            return False
        cx = (o["x0"] + o["x1"]) / 2; cy = (o["top"] + o["bottom"]) / 2
        return x0 <= cx <= x1 and y0 <= cy <= y1
    return page.filter(keep)


def _ocr_words_in(page, x0, y0, x1, y1):
    out = []
    for w in page.words:
        cx = (w["x0"] + w["x1"]) / 2; cy = (w["top"] + w["bottom"]) / 2
        if x0 <= cx <= x1 and y0 <= cy <= y1: out.append(dict(w))
    return out


def text_in_rect(page, rect, kind="text", flag=None):
    """Read the text in a box. If `flag` (a list) is given, an uncertain reading adds its agreement (0..1) to it."""
    W, H = float(page.width), float(page.height)
    if getattr(page, "is_ocr", False):
        ws = _ocr_words_in(page, rect[0] * W, rect[1] * H, rect[2] * W, rect[3] * H)
        base = clean(" ".join(ocr.join_words(ln) for ln in ocr.words_to_lines(ws)))
        try:
            got, ag = ocr.read_crop_ex(page, rect, kind, bool(ocr._AR.search(base)))     # read the box again, enlarged: much more accurate
            got = clean(got)
        except Exception:
            got, ag = "", 0.0
        if flag is not None and kind in ("number", "date", "code") and (not got or ag < ocr.DOUBT):
            flag.append(ag if got else 0.0)
        return got or base
    sub = _chars_in(page, rect[0] * W, rect[1] * H, rect[2] * W, rect[3] * H)
    return clean(fix_arabic(sub.extract_text(x_tolerance=1) or ""))


def convert_value(text, kind):
    if kind == "code":
        return re.sub(r"\s+", "", text).upper()
    if kind == "number":
        s = text.translate(_AR_DIGITS).replace("٬", ",").replace("٫", ".")
        m = re.search(r"-?\(?\d[\d,]*\.?\d*\)?-?", s)
        if m:
            tok = m.group()
            neg = tok.startswith("-") or tok.endswith("-") or tok.startswith("(")
            tok = tok.strip("-()").replace(",", "")
            try:
                v = float(tok); return -v if neg else v
            except ValueError:
                pass
        return text
    if kind == "date":
        s = text.translate(_AR_DIGITS).strip()
        for f in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%Y/%m/%d", "%d.%m.%Y", "%d-%b-%Y", "%d %b %Y", "%d-%m-%y", "%d/%m/%y"):
            try:
                return datetime.strptime(s, f)
            except ValueError:
                continue
        return text
    return text


def read_table(page, tb, flags=None):
    """Rows of cell texts. If `flags` (a list) is given, one dict per returned row is added: {column index: agreement} for uncertain cells."""
    W, H = float(page.width), float(page.height)
    r = tb["rect"]
    is_o = getattr(page, "is_ocr", False)
    if is_o:
        words = _ocr_words_in(page, r[0] * W, r[1] * H, r[2] * W, r[3] * H)
    else:
        sub = _chars_in(page, r[0] * W, r[1] * H, r[2] * W, r[3] * H)
        words = sub.extract_words(x_tolerance=1, keep_blank_chars=False)
    if not words:
        return []
    for w in words:
        w["cy"] = (w["top"] + w["bottom"]) / 2; w["cx"] = (w["x0"] + w["x1"]) / 2
    hs = sorted(w["bottom"] - w["top"] for w in words)
    tol = max(2.0, 0.7 * hs[len(hs) // 2])
    words.sort(key=lambda w: w["cy"])
    rows, cur = [], [words[0]]
    for w in words[1:]:
        if abs(w["cy"] - sum(x["cy"] for x in cur) / len(cur)) <= tol: cur.append(w)
        else: rows.append(cur); cur = [w]
    rows.append(cur)
    cols = tb["columns"]
    out = []                                   # list of [values, flagdict]
    for row in rows:
        cells = [[] for _ in cols]
        for w in sorted(row, key=lambda w: w["x0"]):
            fx = w["cx"] / W
            for i, c in enumerate(cols):
                if c["x0"] <= fx < c["x1"] or (i == len(cols) - 1 and fx >= c["x0"]):
                    cells[i].append(w if is_o else w["text"]); break
        fl = {}
        if is_o:
            vals = []
            for i, (c, col) in enumerate(zip(cells, cols)):
                v = clean(ocr.join_words(c))
                if c and col.get("type") in ("number", "date"):
                    try:
                        v2, ag = ocr.read_box_ex(page, (min(w["x0"] for w in c), min(w["top"] for w in c), max(w["x1"] for w in c), max(w["bottom"] for w in c)), col["type"], False)
                        v2 = clean(v2)
                        if v2: v = v2
                        if not v2 or ag < ocr.DOUBT: fl[i] = ag if v2 else 0.0
                    except Exception:
                        fl[i] = 0.0
                vals.append(v)
            out.append([vals, fl])
        else:
            out.append([[clean(fix_arabic(" ".join(c))) for c in cells], fl])
    if tb.get("merge_wrapped"):
        merged = []
        for vals, fl in out:
            if merged and not vals[0] and any(vals):
                pv, pf = merged[-1]
                merged[-1] = [[(a + " " + b).strip() for a, b in zip(pv, vals)], {**pf, **fl}]
            else:
                merged.append([vals, fl])
        out = merged
    out = [o for o in out if any(o[0])]
    if flags is not None:
        flags.extend(o[1] for o in out)
    return [o[0] for o in out]

    W, H = float(page.width), float(page.height)
    r = tb["rect"]
    is_o = getattr(page, "is_ocr", False)
    if is_o:
        words = _ocr_words_in(page, r[0] * W, r[1] * H, r[2] * W, r[3] * H)
    else:
        sub = _chars_in(page, r[0] * W, r[1] * H, r[2] * W, r[3] * H)
        words = sub.extract_words(x_tolerance=1, keep_blank_chars=False)
    if not words:
        return []
    for w in words:
        w["cy"] = (w["top"] + w["bottom"]) / 2; w["cx"] = (w["x0"] + w["x1"]) / 2
    hs = sorted(w["bottom"] - w["top"] for w in words)
    tol = max(2.0, 0.7 * hs[len(hs) // 2])
    words.sort(key=lambda w: w["cy"])
    rows, cur = [], [words[0]]
    for w in words[1:]:
        if abs(w["cy"] - sum(x["cy"] for x in cur) / len(cur)) <= tol: cur.append(w)
        else: rows.append(cur); cur = [w]
    rows.append(cur)
    cols = tb["columns"]
    out = []
    for row in rows:
        cells = [[] for _ in cols]
        for w in sorted(row, key=lambda w: w["x0"]):
            fx = w["cx"] / W
            for i, c in enumerate(cols):
                if c["x0"] <= fx < c["x1"] or (i == len(cols) - 1 and fx >= c["x0"]):
                    cells[i].append(w if is_o else w["text"]); break
        if is_o:
            vals = []
            for c, col in zip(cells, cols):
                v = clean(ocr.join_words(c))
                if c and col.get("type") in ("number", "date"):
                    try:
                        v2 = clean(ocr.read_box(page, (min(w["x0"] for w in c), min(w["top"] for w in c), max(w["x1"] for w in c), max(w["bottom"] for w in c)), col["type"], False))
                        if v2: v = v2
                    except Exception:
                        pass
                vals.append(v)
            out.append(vals)
        else:
            out.append([clean(fix_arabic(" ".join(c))) for c in cells])
    if tb.get("merge_wrapped"):
        merged = []
        for r in out:
            if merged and not r[0] and any(r):
                merged[-1] = [(a + " " + b).strip() for a, b in zip(merged[-1], r)]
            else:
                merged.append(r)
        out = merged
    return [r for r in out if any(r)]

def extract(path, tpl, flags=None):
    """-> (doc_values dict, table_rows list of lists).
    If `flags` (a dict) is given it gets: flags["doc"] = {field name: agreement}, flags["rows"] = [ {column index: agreement}, ... ]
    for every value that is uncertain and should be checked by a person."""
    doc, trows = {}, []
    if flags is not None:
        flags["doc"] = {}; flags["rows"] = []
    with Doc(path) as d:
        n = d.n
        _tfs = {}
        def tf_of(pg):                      # how far this PDF is shifted compared with the example it was taught on
            if pg not in _tfs: _tfs[pg] = page_transform(d.page(pg), tpl, pg)
            return _tfs[pg]
        for f in tpl.get("fields", []):
            pg = f.get("page", 1) - 1
            if pg >= n:
                doc[f["name"]] = ""; continue
            kind = f.get("type", "text"); fl = []
            val = convert_value(text_in_rect(d.page(pg), _tr(f["rect"], tf_of(pg)), kind, fl), kind)
            doc[f["name"]] = val
            if kind in ("number", "date") and isinstance(val, str):
                fl.append(0.0)                          # expected a number/date but could not make one
            if flags is not None and fl:
                flags["doc"][f["name"]] = min(fl)
        tb = tpl.get("table")
        if tb and tb.get("columns"):
            start = tb.get("page", 1) - 1
            pages = range(start, n) if tb.get("all_pages") else [start]
            tbx = _tr_table(tb, tf_of(start))
            for pg in pages:
                if pg >= n: break
                fl = []
                got = read_table(d.page(pg), tbx, fl)
                for r, rf in zip(got, fl):
                    row = []
                    for i, (v, c) in enumerate(zip(r, tb["columns"])):
                        t = c.get("type", "text"); cvv = convert_value(v, t)
                        row.append(cvv)
                        if t in ("number", "date") and isinstance(cvv, str) and v:
                            rf[i] = 0.0
                    trows.append(row)
                    if flags is not None: flags["rows"].append(rf)
    return doc, trows

def _page_pic(page):
    im = getattr(page, "_pic", None)
    if im is None:
        im = (page.img if hasattr(page, "img") else page.to_image(resolution=110).original).convert("L")
        try: page._pic = im
        except Exception: pass
    return im


def thumb_of(im, rect, size=24):
    from PIL import ImageOps
    W, H = im.size
    x0, y0 = max(0, int(rect[0] * W)), max(0, int(rect[1] * H))
    box = (x0, y0, max(x0 + 2, min(W, int(rect[2] * W))), max(y0 + 2, min(H, int(rect[3] * H))))
    return list(ImageOps.autocontrast(im.crop(box)).resize((size, size)).getdata())


def crop_thumb(path, pg, rect, size=24):
    """Small grey picture of the boxed area (fractions of the page) – used to recognise logos / non-text identifiers."""
    with Doc(path) as d:
        return thumb_of(_page_pic(d.page(pg)), rect, size)


# ---- finding where things really are on THIS pdf (so a shifted / differently scanned PDF still reads the right boxes)
def _page_words(page):
    w = getattr(page, "_wl", None)
    if w is None:
        if getattr(page, "is_ocr", False): w = page.words
        else: w = [dict(x0=x["x0"], x1=x["x1"], top=x["top"], bottom=x["bottom"], text=clean(fix_arabic(x["text"]))) for x in page.extract_words(x_tolerance=1)]
        try: page._wl = w
        except Exception: pass
    return w


def text_bbox(page, rect):
    """Box (page fractions) around the words that are inside rect."""
    W, H = float(page.width), float(page.height)
    ws = [w for w in _page_words(page) if rect[0] * W <= (w["x0"] + w["x1"]) / 2 <= rect[2] * W and rect[1] * H <= (w["top"] + w["bottom"]) / 2 <= rect[3] * H]
    if not ws: return None
    return [min(w["x0"] for w in ws) / W, min(w["top"] for w in ws) / H, max(w["x1"] for w in ws) / W, max(w["bottom"] for w in ws) / H]


def ident_bbox(page, rect, text):
    """Where the identifier text sits on the taught page, measured the same way it is found later."""
    return (find_text(page, text, _ctr(rect), rect) if text else None) or text_bbox(page, rect)


def _ctr(b): return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)


def find_text(page, text, near, within=None):
    W, H = float(page.width), float(page.height); k = len(text.split()); best = None
    ocr_page = getattr(page, "is_ocr", False); th = 0.75 if ocr_page else 0.85; want = norm(text)
    for ln in ocr.words_to_lines(_page_words(page), 6.0 if ocr_page else 1.5):
        for n in range(max(1, k - 1), k + 2):
            for i in range(0, len(ln) - n + 1):
                seg = ln[i:i + n]; got = ocr.join_words(seg)
                if not similar(got, text, th): continue
                sc = 1.0 if norm(got) == want else difflib.SequenceMatcher(None, norm(got), want).ratio()
                bb = [min(w["x0"] for w in seg) / W, min(w["top"] for w in seg) / H, max(w["x1"] for w in seg) / W, max(w["bottom"] for w in seg) / H]
                c = _ctr(bb); d = ((c[0] - near[0]) ** 2 + (c[1] - near[1]) ** 2) ** .5
                if within is not None:
                    if not (within[0] <= c[0] <= within[2] and within[1] <= c[1] <= within[3]): continue
                elif d > 0.3: continue
                if (best is None or (sc, -d) > best[0]): best = ((sc, -d), bb)
    return best[1] if best else None


def anchor_for(page, ident):
    """(where it was taught, where it is now) as page-fraction centres, or None if this identifier is not on the page."""
    try:
        if ident.get("thumb"):
            im = _page_pic(page); r = ident["rect"]; best = (0.8, None)
            for sy in range(-5, 6):
                for sx in range(-5, 6):
                    q = [r[0] + sx * .015, r[1] + sy * .015, r[2] + sx * .015, r[3] + sy * .015]
                    if q[0] < 0 or q[1] < 0 or q[2] > 1 or q[3] > 1: continue
                    s = thumb_score(thumb_of(im, q), ident["thumb"])
                    if s > best[0]: best = (s, (sx * .015, sy * .015))
            if best[1] is None: return None
            c = _ctr(r); return c, (c[0] + best[1][0], c[1] + best[1][1])
        if not ident.get("text"): return None
        if not ident.get("tb"): return None         # position of the text itself unknown (set when the type is saved)
        exp = _ctr(ident["tb"])
        bb = find_text(page, ident["text"], exp)
        return (exp, _ctr(bb)) if bb else None
    except Exception:
        return None


def _fit1(pairs):
    es = [e for e, f in pairs]; fs = [f for e, f in pairs]
    if len(pairs) >= 2 and max(es) - min(es) > 0.4:
        me, mf = sum(es) / len(es), sum(fs) / len(fs)
        s = sum((e - me) * (f - mf) for e, f in pairs) / sum((e - me) ** 2 for e in es)
        if 0.95 <= s <= 1.05: return s, mf - s * me
    ds = sorted(f - e for e, f in pairs)
    return 1.0, ds[len(ds) // 2]


def content_origin(page):
    W, H = float(page.width), float(page.height); ws = _page_words(page)
    if len(ws) < 5: return None
    xs = sorted(w["x0"] for w in ws); ys = sorted(w["top"] for w in ws); i = int(len(ws) * 0.02)
    return [xs[i] / W, ys[i] / H]


def page_transform(page, tpl, pg):
    """(sx, dx, sy, dy): new = old*s + d, from the identifiers found on this page (or, failing that, the page's text origin)."""
    anchors = []
    for i in tpl.get("identifiers", []):
        if i.get("page", 1) - 1 != pg: continue
        a = anchor_for(page, i)
        if a: anchors.append(a)
    tf = (1.0, 0.0, 1.0, 0.0)
    if anchors:
        sx, dx = _fit1([(e[0], f[0]) for e, f in anchors]); sy, dy = _fit1([(e[1], f[1]) for e, f in anchors])
        tf = (sx, dx, sy, dy)
    else:
        ref = (tpl.get("ref") or {}).get(str(pg + 1)); now = content_origin(page) if ref else None
        if ref and now: tf = (1.0, now[0] - ref[0], 1.0, now[1] - ref[1])
    return tf if abs(tf[1]) < 0.25 and abs(tf[3]) < 0.25 else (1.0, 0.0, 1.0, 0.0)


def _tr(r, tf):
    sx, dx, sy, dy = tf
    return [r[0] * sx + dx, r[1] * sy + dy, r[2] * sx + dx, r[3] * sy + dy]


def _tr_table(tb, tf):
    sx, dx, sy, dy = tf; tb = dict(tb); tb["rect"] = _tr(tb["rect"], tf)
    tb["columns"] = [dict(c, x0=c["x0"] * sx + dx, x1=c["x1"] * sx + dx) for c in tb["columns"]]
    return tb


def reference_origins(path, tpl):
    """Where the text starts on each page used by the template (saved so a shifted PDF can be lined up later)."""
    ref = {}
    with Doc(path) as d:
        pgs = {f.get("page", 1) for f in tpl.get("fields", [])} | {i.get("page", 1) for i in tpl.get("identifiers", [])}
        if tpl.get("table"): pgs.add(tpl["table"].get("page", 1))
        for p in sorted(pgs):
            if 1 <= p <= d.n:
                for i in tpl.get("identifiers", []):
                    if i.get("page", 1) == p and i.get("text") and not i.get("thumb"):
                        i["tb"] = ident_bbox(d.page(p - 1), i["rect"], i["text"]) or i.get("tb")
                o = content_origin(d.page(p - 1))
                if o: ref[str(p)] = o
    return ref


def thumb_score(a, b):
    n = len(a); ma, mb = sum(a) / n, sum(b) / n
    va = sum((x - ma) ** 2 for x in a); vb = sum((y - mb) ** 2 for y in b)
    if va < 1 or vb < 1: return 0.0
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (va * vb) ** 0.5


def similar(a, b, th=0.85):
    a, b = norm(a), norm(b)
    return a == b or (len(a) >= 5 and difflib.SequenceMatcher(None, a, b).ratio() >= th)


def matches(path, tpl):
    """Number of identifier texts found at their place in the PDF (0 unless ALL are found)."""
    ids = tpl.get("identifiers", [])
    if not ids:
        return 0
    try:
        with Doc(path) as d:
            for i in ids:
                pg = i.get("page", 1) - 1
                if pg >= d.n: return 0
                if anchor_for(d.page(pg), i): continue            # found (even if shifted a little)
                if i.get("thumb") or not similar(text_in_rect(d.page(pg), i["rect"]), i["text"]): return 0
    except Exception:
        return 0
    return len(ids)


def detect_template(path, templates):
    best, score = None, 0
    for t in templates:
        s = matches(path, t)
        if s > score: best, score = t, s
    return best


def safe_name(s):
    return re.sub(r'[\\/:*?"<>|]+', "_", s).strip() or "template"


def _columns(tpl):
    """Ordered output columns: list of dicts(key, kind 'f'|'t', idx, name, type, total). Hidden ones left out."""
    fields = tpl.get("fields", [])
    tb = tpl.get("table") if tpl.get("table") and tpl["table"].get("columns") else None
    items = {}
    for i, f in enumerate(fields):
        items[f.get("id") or f"f{i}"] = ("f", i, f)
    if tb:
        for i, c in enumerate(tb["columns"]):
            items[c.get("id") or f"t{i}"] = ("t", i, c)
    order = [k for k in (tpl.get("order") or []) if k in items] + [k for k in items if k not in (tpl.get("order") or [])]
    cols = []
    for k in order:
        kind, i, o = items[k]
        if o.get("hide"): continue
        cols.append(dict(key=k, kind=kind, idx=i, name=o["name"], type=o.get("type", "text"), total=bool(o.get("total"))))
    return cols, tb


def _style_cell(c):
    c.border = BOX
    if isinstance(c.value, datetime): c.number_format = "DD-MM-YYYY"
    elif isinstance(c.value, float): c.number_format = MONEY
    elif isinstance(c.value, str): c.number_format = "@"


def write_workbook(tpl, results, outdir, add_source=False):
    """results: list of (filename, doc_values, table_rows) or (filename, doc_values, table_rows, flags).
    Uncertain values are painted yellow with a comment."""
    wb = Workbook(); ws = wb.active; ws.title = safe_name(tpl["name"])[:31]
    cols, tb = _columns(tpl)
    fields = tpl.get("fields", [])
    tall = tb["columns"] if tb else []
    json_records = []
    for item in results:
        fname, doc, trows = item[:3]
        fl = item[3] if len(item) > 3 else {}
        fd = fl.get("doc", {}); rf = fl.get("rows", [])
        json_records.append({
            "source_file": fname,
            "fields": doc,
            "table_rows": trows,
            "needs_check": {
                "fields": list(fd),
                "table_cells": [[i, tall[c]["name"]] for i, r in enumerate(rf) for c in r if c < len(tall)],
            },
        })
    base_name = safe_name(tpl["name"])
    json_out = os.path.join(outdir, base_name + ".json")
    with open(json_out, "w", encoding="utf-8") as jf:
        json.dump({"template": tpl["name"], "layout": tpl.get("layout", "rows"), "records": json_records}, jf, ensure_ascii=False, indent=2, default=str)

    if tpl.get("layout") == "blocks":                 # one block per PDF: Name | Value, then its table
        r = 1
        for item in results:
            fname, doc, trows = item[:3]
            fl = item[3] if len(item) > 3 else {}
            fd = fl.get("doc", {}); rf = fl.get("rows", [])
            ws.cell(r, 1, fname).font = Font(bold=True, color="FFFFFF")
            for j in range(1, 4): ws.cell(r, j).fill = NAVY
            r += 1
            for c in cols:
                if c["kind"] != "f": continue
                nm = fields[c["idx"]]["name"]
                ws.cell(r, 1, c["name"]).font = Font(bold=True)
                v = ws.cell(r, 2, doc.get(nm, "")); _style_cell(v); ws.cell(r, 1).border = BOX
                if nm in fd: _mark(v)
                r += 1
            tcols = [c for c in cols if c["kind"] == "t"]
            if tcols and trows:
                r += 1
                for j, c in enumerate(tcols, 1):
                    h = ws.cell(r, j, c["name"]); h.font = Font(bold=True); h.fill = BAND; h.border = BOX
                r += 1
                first = r
                for k, tr in enumerate(trows):
                    for j, c in enumerate(tcols, 1):
                        cell = ws.cell(r, j, tr[c["idx"]]); _style_cell(cell)
                        if k < len(rf) and c["idx"] in rf[k]: _mark(cell)
                    r += 1
                if any(c["total"] for c in tcols):
                    ws.cell(r, 1, "Total").font = Font(bold=True)
                    for j, c in enumerate(tcols, 1):
                        if c["total"]:
                            L = get_column_letter(j); x = ws.cell(r, j, f"=SUM({L}{first}:{L}{r - 1})"); x.number_format = MONEY; x.font = Font(bold=True)
                    r += 1
            r += 1
        for j, w in enumerate([30, 40, 18, 18, 18, 18], 1): ws.column_dimensions[get_column_letter(j)].width = w
        out = os.path.join(outdir, base_name + ".xlsx"); wb.save(out); return [out, json_out]

    heads = (["Source file"] if add_source else []) + [c["name"] for c in cols]
    totals = ([False] if add_source else []) + [c["total"] for c in cols]
    ws.append(heads)
    repeat = tb.get("repeat_fields", True) if tb else True
    for item in results:
        fname, doc, trows = item[:3]
        fl = item[3] if len(item) > 3 else {}
        fd = fl.get("doc", {}); rf = fl.get("rows", [])

        def build(trow, first, rflags):
            row = [fname] if add_source else []
            off = len(row); mk = []
            for k, c in enumerate(cols):
                if c["kind"] == "f":
                    nm = fields[c["idx"]]["name"]; show = repeat or first
                    row.append(doc.get(nm, "") if show else "")
                    if show and nm in fd: mk.append(off + k + 1)
                else:
                    row.append(trow[c["idx"]] if trow else "")
                    if trow and c["idx"] in rflags: mk.append(off + k + 1)
            return row, mk

        def put(row, mk):
            ws.append(row)
            for colno in mk: _mark(ws.cell(ws.max_row, colno))

        if any(c["kind"] == "t" for c in cols) and trows:
            for k, tr in enumerate(trows): put(*build(tr, k == 0, rf[k] if k < len(rf) else {}))
        else:
            put(*build(None, True, {}))
    n = ws.max_row
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = NAVY
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for row in ws.iter_rows(min_row=2, max_row=n):
        for c in row: _style_cell(c)
    if any(totals):
        r = ws.max_row + 1
        ws.cell(r, 1, "Total")
        for j, tt in enumerate(totals, 1):
            if tt:
                L = get_column_letter(j); ws.cell(r, j, f"=SUM({L}2:{L}{n})").number_format = MONEY
        for c in ws[r]: c.font = Font(bold=True); c.fill = BAND
    for j, h in enumerate(heads, 1):
        width = max([len(str(h))] + [len(str(ws.cell(i, j).value or "")) for i in range(2, min(n, 200) + 1)])
        ws.column_dimensions[get_column_letter(j)].width = min(max(12, width + 3), 60)
    ws.freeze_panes = "A2"
    out = os.path.join(outdir, base_name + ".xlsx"); wb.save(out)
    return [out, json_out]
    
# ---------------------------------------------------------------- storage
def template_dir(base):
    d = os.path.join(base, "templates"); os.makedirs(d, exist_ok=True); return d


def load_all(base):
    out = []
    d = template_dir(base)
    for n in sorted(os.listdir(d)):
        if n.lower().endswith(".json") and not n.lower().endswith(".sample.pdf"):
            try:
                with open(os.path.join(d, n), encoding="utf-8") as f: out.append(json.load(f))
            except Exception:
                pass
    return out


def save(base, tpl):
    tpl["name"] = clean(tpl.get("name", "")) or "Untitled"
    tpl.setdefault("created", datetime.now().strftime("%Y-%m-%d %H:%M"))
    with open(os.path.join(template_dir(base), safe_name(tpl["name"]) + ".json"), "w", encoding="utf-8") as f:
        json.dump(tpl, f, ensure_ascii=False, indent=1)


def sample_path(base, name):
    return os.path.join(template_dir(base), safe_name(name) + ".sample.pdf")


def delete(base, name):
    for p in (os.path.join(template_dir(base), safe_name(name) + ".json"), sample_path(base, name)):
        if os.path.exists(p): os.remove(p)