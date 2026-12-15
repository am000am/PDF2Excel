"""PDF -> Excel conversion engine (no GUI). Used by app.py and by the command line."""
import os, re, json, sys
from collections import OrderedDict
from datetime import datetime

import pdfplumber
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

KINDS = OrderedDict([
    ("auto",    "Auto-detect (recommended)"),
    ("mawani",  "Mawani demurrage invoices"),
    ("tas",     "TAS appointment invoices"),
    ("soa",     "Statement of account (SOA)"),
    ("generic", "Any other PDF (text and tables)"),
])

# Names printed on the Mawani invoices. They are Arabic text that cannot be
# read reliably from the PDF, so they are taken from here. Edit config.json
# (created next to the program on first run) if they ever change.
DEFAULTS = {
    "mawani_biller_name": "الهيئة العامة للموانئ",
    "mawani_consumer_name": "عبدالله عمر عباس",
    "mawani_importer_name": "شركة اسماعيل ابوداود وبروكتر اند قامبل المحدودة",
    "mawani_description": "Container Fees Details",
}

def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

def load_config():
    cfg = dict(DEFAULTS)
    path = os.path.join(os.environ.get("PDF2EXCEL_DATA") or app_dir(), "config.json")
    try:
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                cfg.update(json.load(f))
        else:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(DEFAULTS, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    return cfg

def write_json_file(out_path, payload):
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2, default=str)
    return out_path

# ------------------------------------------------------------------ helpers
NAVY = PatternFill("solid", fgColor="1F5F7A")
BAND = PatternFill("solid", fgColor="E8F0F4")
THIN = Side(style="thin", color="BBBBBB")
BOX = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
MONEY_FMT = "#,##0.00;-#,##0.00"


# ---- Arabic fix: many PDFs store Arabic in visual (left-to-right) order, which shows up
# in Excel with every word spelled backwards. This puts the letters back in reading order.
import unicodedata
_AR = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")

def fix_arabic(text):
    if not text or not _AR.search(text):
        return text
    out = []
    for line in text.split("\n"):
        if not _AR.search(line):
            out.append(line); continue
        line = line.replace("\x00", "")
        for i, (k, v) in enumerate(_LIG.items()):             # ligatures (lam-alef, Allah) must expand AFTER reversing
            line = line.replace(k, chr(0xE000 + i))
        line = unicodedata.normalize("NFKC", line)            # presentation forms -> normal letters
        toks = line.split(" ")
        res, run = [], []
        def flush():
            if run:
                for w in reversed(run):                           # words of an Arabic run come in reverse order
                    res.append(_rev_word(w))
                run.clear()
        for t in toks:
            if _AR.search(t): run.append(t)
            else:
                flush(); res.append(t)
        flush()
        out.append(" ".join(res))
    return "\n".join(out)

_LIG = {"\uFEF5": "لآ", "\uFEF6": "لآ", "\uFEF7": "لأ", "\uFEF8": "لأ", "\uFEF9": "لإ", "\uFEFA": "لإ",
        "\uFEFB": "لا", "\uFEFC": "لا", "\uFDF2": "الله"}

def _rev_word(w):
    """Reverse the letters of one Arabic word but keep numbers/Latin pieces readable."""
    parts = re.findall(r"[0-9A-Za-z][0-9A-Za-z.,/:%\-]*|.", w, re.S)
    w = "".join(reversed(parts))
    for i, v in enumerate(_LIG.values()):
        w = w.replace(chr(0xE000 + i), v)
    return w

def read_pages(path):
    """Return list of page texts (x_tolerance=1 keeps the spaces between words)."""
    pages = []
    with pdfplumber.open(path) as pdf:
        for p in pdf.pages:
            pages.append(fix_arabic(p.extract_text(x_tolerance=1) or ""))
    return pages

def style_header(ws, row=1):
    for c in ws[row]:
        if c.value is not None:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = NAVY
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

def set_widths(ws, widths):
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w

def money(s):
    """'1,234.50-' -> -1234.5"""
    s = s.strip()
    neg = s.endswith("-") or s.startswith("-")
    v = float(s.strip("-").replace(",", ""))
    return -v if neg else v

def detect(path, pages=None):
    pages = pages if pages is not None else read_pages(path)
    t = "\n".join(pages)
    if not t.strip():
        return "generic"
    if "Demurrage" in t or ("Saudi Port Authority" in t and "Sdad" in t):
        return "mawani"
    if re.search(r"TAS\d{17}", t):
        return "tas"
    if "Statement of Account" in t and re.search(r"Ship\s*To", t):
        return "soa"
    return "generic"

# ------------------------------------------------------------------ Mawani
def parse_mawani(path, pages):
    t = "\n".join(pages)
    m = re.search(r"\b([A-Z]{4,8}\d{10,})\s+(\d{2}-\d{2}-\d{4})\s+(INV\d+)", t)
    if not m:
        raise ValueError("Could not find bill / date / invoice number")
    bill, date, inv = m.groups()
    sd = re.search(r"\b(0020\d{10})\b", t)
    amt = None
    i = t.find("Total Invoice Amount Due")
    if i >= 0:
        n = re.search(r"(\d[\d,]*\.\d\d)", t[i + 24:])
        if n:
            amt = money(n.group(1))
    if amt is None:
        raise ValueError("Could not find 'Total Invoice Amount Due'")
    conts = list(OrderedDict.fromkeys(re.findall(r"\b([A-Z]{4} \d{7})\b", t)))
    return dict(bill=bill, date=datetime.strptime(date, "%d-%m-%Y"), inv=inv,
                sdad=sd.group(1) if sd else "", amount=amt, containers=conts)

def write_mawani(recs, outdir, cfg):
    wb = Workbook(); ws = wb.active; ws.title = "Invoices"
    headers = ["#", "Bill Number", "Invoice Number", "Sdad Number", "Issue Date", "Biller Name",
               "Consumer Name", "Importer Name", "Description", "Price After VAT (SAR)"]
    ws.append(headers)
    json_rows = []
    for i, r in enumerate(recs, 1):
        row_vals = [i, r["bill"], r["inv"], r["sdad"], r["date"], cfg["mawani_biller_name"],
                    cfg["mawani_consumer_name"], cfg["mawani_importer_name"], cfg["mawani_description"], r["amount"]]
        ws.append(row_vals)
        json_rows.append({
            "index": i,
            "bill_number": r["bill"],
            "invoice_number": r["inv"],
            "sdad_number": r["sdad"],
            "issue_date": r["date"].strftime("%Y-%m-%d") if hasattr(r["date"], "strftime") else r["date"],
            "biller_name": cfg["mawani_biller_name"],
            "consumer_name": cfg["mawani_consumer_name"],
            "importer_name": cfg["mawani_importer_name"],
            "description": cfg["mawani_description"],
            "price_after_vat_sar": r["amount"],
            "containers": r.get("containers", []),
        })
    n = ws.max_row
    ws.append([]); ws.append(["", "Total", "", "", "", "", "", "", "", f"=SUM(J2:J{n})"])
    style_header(ws)
    for row in ws.iter_rows(min_row=2, max_row=n):
        for c in row: c.border = BOX
        row[4].number_format = "DD-MM-YYYY"; row[9].number_format = MONEY_FMT
        for k in (1, 2, 3): row[k].number_format = "@"
    for c in ws[n + 2]: c.font = Font(bold=True)
    ws.cell(n + 2, 10).number_format = MONEY_FMT
    set_widths(ws, [5, 22, 22, 18, 13, 24, 22, 48, 24, 20])
    ws.freeze_panes = "A2"; ws.auto_filter.ref = f"A1:J{n}"
    out = os.path.join(outdir, "Mawani_Invoices.xlsx"); wb.save(out)
    json_out = write_json_file(os.path.join(outdir, "Mawani_Invoices.json"), {
        "type": "mawani",
        "total_amount": round(sum(r["amount"] for r in recs), 2),
        "items": json_rows,
    })
    return [out, json_out]

# ------------------------------------------------------------------ TAS
def parse_tas(path, pages):
    t = "\n".join(pages)
    appts = list(OrderedDict.fromkeys(re.findall(r"\b(TAS\d{17})\b", t)))
    conts = list(OrderedDict.fromkeys(re.findall(r"\b([A-Z]{4} \d{7})\b", t)))
    if not appts:
        raise ValueError("No appointment number (TAS...) found")
    return dict(appts=appts, containers=conts)

def write_tas(recs, outdir):
    wb = Workbook(); ws = wb.active; ws.title = "Appointments"
    ws.append(["Appointment No.", "Container No."])
    seen = set()
    json_rows = []
    for r in recs:
        for a in r["appts"]:
            for c in (r["containers"] or [""]):
                if (a, c) in seen: continue
                seen.add((a, c)); ws.append([a, c])
                json_rows.append({"appointment_no": a, "container_no": c})
    style_header(ws)
    for row in ws.iter_rows(min_row=2):
        for c in row: c.border = BOX; c.number_format = "@"
        if not row[1].value:
            for c in row: c.fill = PatternFill("solid", fgColor="FFF2CC")
    set_widths(ws, [26, 18]); ws.freeze_panes = "A2"
    out = os.path.join(outdir, "Appointments_Containers.xlsx"); wb.save(out)
    json_out = write_json_file(os.path.join(outdir, "Appointments_Containers.json"), {
        "type": "tas",
        "items": json_rows,
    })
    return [out, json_out]

# ------------------------------------------------------------------ SOA
DATE_RE = re.compile(r"^\s*(\d{2}-[A-Z]{3}-\d{4})\s")
ROW_RE = re.compile(r"^\s*(\d{2}-[A-Z]{3}-\d{4})\s+(.*?)\s+(Prod ?Inv|Adj|Payment|[A-Za-z][A-Za-z ]*?)\s+"
                    r"(\d{2}-[A-Z]{3}-\d{4})\s+([\d,]+\.\d\d-?)\s+(\w{3})\s*(\S*)\s*$")
SUB_RE = re.compile(r"Sub-?total\s*\(\s*Ship\s*To\s*:\s*(\w+)\s*\)\s*:?\s*([\d,]+\.\d\d-?)", re.I)

def parse_soa(path, pages):
    text = "\n".join(pages)
    cut = text.find("Remittance Advice")
    if cut >= 0:
        text = text[:cut]
    acct = re.search(r"Account\s*:\s*(\d+)", text)
    closing = re.search(r"Closing\s+([\d,]+\.\d\d-?)", text)
    sections, cur, bad = [], [], []
    for line in text.split("\n"):
        if DATE_RE.match(line):
            m = ROW_RE.match(line)
            if not m:
                bad.append(line); continue
            d, mid, typ, due, amt, cur_c, clr = m.groups()
            toks = mid.split()
            if not toks:
                bad.append(line); continue
            inv = toks[-1]; rest = toks[:-1]; deliv = ""
            if rest and re.fullmatch(r"\d{9}", rest[-1]):
                deliv = rest.pop()
            cur.append((datetime.strptime(d, "%d-%b-%Y"), " ".join(rest), deliv, inv,
                        typ.replace("ProdInv", "Prod Inv").strip(),
                        datetime.strptime(due, "%d-%b-%Y"), money(amt), cur_c, clr))
        else:
            s = SUB_RE.search(line)
            if s:
                sections.append((s.group(1), cur, money(s.group(2)))); cur = []
    if cur:
        sections.append(("Remaining", cur, None))
    return dict(account=acct.group(1) if acct else "", closing=money(closing.group(1)) if closing else None,
                sections=sections, bad=bad)

def write_soa(rec, outdir, log):
    wb = Workbook(); wb.remove(wb.active)
    H = ["Doc Date", "Your Order Number", "Delivery Document", "Invoice Number", "Doc Type", "Due Date",
         "Trxn Amount", "Trxn Currncy", "Clearing Doc"]
    secs = rec["sections"]
    json_sections = []
    for k, (name, rows, sub) in enumerate(secs):
        ws = wb.create_sheet(f"Ship To {name}"[:31]); ws.append(H)
        sec_rows = []
        for r in rows:
            ws.append(list(r))
            sec_rows.append({
                "doc_date": r[0].strftime("%Y-%m-%d") if hasattr(r[0], "strftime") else r[0],
                "your_order_number": r[1],
                "delivery_document": r[2],
                "invoice_number": r[3],
                "doc_type": r[4],
                "due_date": r[5].strftime("%Y-%m-%d") if hasattr(r[5], "strftime") else r[5],
                "trxn_amount": r[6],
                "trxn_currency": r[7],
                "clearing_doc": r[8],
            })
        n = ws.max_row
        calc = round(sum(r[6] for r in rows), 2)
        if sub is None: sub = calc
        ws.append([f"Sub-total (Ship To: {name})", "", "", "", "", "", sub, "EGP", ""])
        last = n + 1
        if k == len(secs) - 1 and rec["closing"] is not None:
            ws.append(["Closing Balance", "", "", "", "", "", rec["closing"], "EGP", ""]); last = n + 2
        style_header(ws)
        for row in ws.iter_rows(min_row=2, max_row=n):
            row[0].number_format = row[5].number_format = "DD-MMM-YYYY"; row[6].number_format = MONEY_FMT
            for j in (1, 2, 3, 8): row[j].number_format = "@"
        for rr in range(n + 1, last + 1):
            for c in ws[rr]: c.font = Font(bold=True); c.fill = BAND
            ws.cell(rr, 7).number_format = MONEY_FMT
        for c in ws[n + 1]: c.border = Border(top=Side(style="medium"))
        set_widths(ws, [13, 20, 18, 16, 11, 13, 18, 13, 15])
        ws.freeze_panes = "A2"; ws.auto_filter.ref = f"A1:I{n}"
        ok = abs(calc - sub) < 0.01
        log(f"   {ws.title}: {len(rows)} rows, sub-total {sub:,.2f} " + ("(matches the rows)" if ok else f"(WARNING: rows add up to {calc:,.2f})"))
        json_sections.append({
            "ship_to": name,
            "subtotal": sub,
            "calculated_total": calc,
            "rows": sec_rows,
        })
    for b in rec["bad"]:
        log(f"   WARNING: line not understood and skipped: {b.strip()[:80]}")
    base_name = f"SOA_{rec['account'] or 'statement'}"
    out = os.path.join(outdir, f"{base_name}.xlsx"); wb.save(out)
    json_out = write_json_file(os.path.join(outdir, f"{base_name}.json"), {
        "type": "soa",
        "account": rec.get("account", ""),
        "closing_balance": rec.get("closing"),
        "sections": json_sections,
        "unparsed_lines": rec.get("bad", []),
    })
    return [out, json_out]

# ------------------------------------------------------------------ generic
def write_generic(paths, outdir, log):
    wb = Workbook(); ws = wb.active; ws.title = "All Pages"
    r = 1
    json_pages = []
    for path in paths:
        with pdfplumber.open(path) as pdf:
            for pn, page in enumerate(pdf.pages, 1):
                r += 1
                for i in range(1, 11): ws.cell(r, i).fill = NAVY
                ws.cell(r, 1, f"{os.path.basename(path)} — PAGE {pn}").font = Font(bold=True, color="FFFFFF")
                r += 1
                tables = []
                try: tables = page.extract_tables()
                except Exception: pass
                text = fix_arabic(page.extract_text(x_tolerance=1) or "")
                page_record = {
                    "file": os.path.basename(path),
                    "page": pn,
                    "mode": "text",
                    "text": text,
                    "tables": [],
                    "lines": [],
                }
                if len(page.chars) < 5:
                    import ocr
                    page_record["mode"] = "ocr"
                    try:
                        op = ocr.read_page(path, pn - 1)
                        for line in ocr.words_to_lines(op.words):
                            cells = ocr.line_cells(line)
                            page_record["lines"].append(cells)
                            for j, v in enumerate(cells, 1): ws.cell(r, j, v)
                            r += 1
                    except Exception as ex:
                        page_record["error"] = str(ex)
                        ws.cell(r, 1, f"[Could not read this scanned page: {ex}]"); r += 1
                    json_pages.append(page_record)
                    continue
                if tables:
                    page_record["mode"] = "tables"
                    for tb in tables:
                        cleaned_tb = []
                        for row in tb:
                            cleaned_row = [fix_arabic((v or "").replace("\n", " ")) for v in row]
                            cleaned_tb.append(cleaned_row)
                            for j, v in enumerate(cleaned_row, 1):
                                c = ws.cell(r, j, v); c.border = BOX
                            r += 1
                        page_record["tables"].append(cleaned_tb)
                        r += 1
                elif text.strip():
                    page_record["mode"] = "lines"
                    for line in text.split("\n"):
                        parts = re.split(r"\s{2,}", line.strip())
                        page_record["lines"].append(parts)
                        for j, v in enumerate(parts, 1): ws.cell(r, j, v)
                        r += 1
                else:
                    page_record["mode"] = "empty"
                    ws.cell(r, 1, "[No readable text on this page — it is a scan/picture. OCR is not included in this program.]")
                    r += 1
                json_pages.append(page_record)
    set_widths(ws, [28, 22, 22, 22, 18, 18, 18, 18, 18, 18])
    out = os.path.join(outdir, "PDF_content.xlsx"); wb.save(out)
    json_out = write_json_file(os.path.join(outdir, "PDF_content.json"), {
        "type": "generic",
        "pages": json_pages,
    })
    return [out, json_out]

# ------------------------------------------------------------------ driver
def convert(files, kind="auto", outdir=".", log=print, progress=None):
    cfg = load_config()
    os.makedirs(outdir, exist_ok=True)
    groups = OrderedDict()
    total = len(files)
    for i, f in enumerate(files, 1):
        name = os.path.basename(f)
        try:
            pages = read_pages(f)
            k = kind if kind != "auto" else detect(f, pages)
            if not "".join(pages).strip():
                import ocr
                if not ocr.available():
                    log(f"!! {name}: scanned picture and the OCR program was not found. Skipped.")
                    if progress: progress(i, total)
                    continue
                log(f"   {name}: scanned picture — reading it with OCR (slow, about 15 s per page)")
                k = "generic"
            if not "".join(pages).strip(): rec = f
            elif k == "mawani": rec = parse_mawani(f, pages)
            elif k == "tas": rec = parse_tas(f, pages)
            elif k == "soa": rec = parse_soa(f, pages)
            else: rec = f
            groups.setdefault(k, []).append(rec)
            log(f"OK {name}  [{KINDS.get(k, k).split(' (')[0]}]")
        except Exception as e:
            log(f"!! {name}: {e}")
        if progress: progress(i, total)
    outs = []
    if "mawani" in groups:
        outs.extend(write_mawani(groups["mawani"], outdir, cfg))
        tot = sum(r["amount"] for r in groups["mawani"])
        log(f"-> Mawani: {len(groups['mawani'])} invoices, total {tot:,.2f}")
        seen = {}
        for r in groups["mawani"]: seen.setdefault((r["bill"]), []).append(r["inv"])
        for b, v in seen.items():
            if len(v) > 1: log(f"   NOTE: bill {b} has {len(v)} invoices: {', '.join(v)}")
    if "tas" in groups:
        outs.extend(write_tas(groups["tas"], outdir))
        log(f"-> TAS: {len(groups['tas'])} files")
    for rec in groups.get("soa", []):
        log(f"-> SOA account {rec['account']}")
        outs.extend(write_soa(rec, outdir, log))
    if "generic" in groups:
        outs.extend(write_generic(groups["generic"], outdir, log))
    return outs

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Convert PDFs to Excel")
    ap.add_argument("files", nargs="+"); ap.add_argument("-t", "--type", default="auto", choices=list(KINDS))
    ap.add_argument("-o", "--out", default=".")
    a = ap.parse_args()
    convert(a.files, a.type, a.out)

    