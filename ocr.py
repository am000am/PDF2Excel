"""Reads scanned PDFs: finds which way each page is turned, rotates it upright, and reads the words (English + Arabic).
Needs the Tesseract OCR program (the Windows build script puts it inside PDF2Excel.exe)."""
import os, re, sys, shutil, subprocess, tempfile, threading
from PIL import Image, ImageOps, ImageFilter
import pdfplumber

LANG = "eng+ara"
_CACHE = {}
_LOCK = threading.Lock()
DOUBT = 0.6          # a value read with less agreement than this is marked "check me"
HOOK = [None]        # the server sets this to show "reading page n" while OCR runs


def _base():
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def tesseract_path():
    local = os.path.join(_base(), "tesseract", "tesseract.exe" if os.name == "nt" else "tesseract")
    if os.path.exists(local):
        os.environ.setdefault("TESSDATA_PREFIX", os.path.join(_base(), "tesseract", "tessdata"))
        return local
    p = shutil.which("tesseract")
    if p: return p
    if os.name == "nt":
        for c in (r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"):
            if os.path.exists(c): return c
    return None


def available():
    return tesseract_path() is not None


def _run(args, timeout=240):
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = 0x08000000      # no black console window
    return subprocess.run([tesseract_path()] + args, capture_output=True, timeout=timeout, **kw)


def detect_rotation(img_path, img):
    """Degrees clockwise the picture must be turned to stand upright (0/90/180/270)."""
    r = _run([img_path, "stdout", "--psm", "0"])
    m = re.search(r"Rotate:\s*(\d+)", r.stdout.decode("utf-8", "ignore"))
    if m and "Orientation confidence" in r.stdout.decode("utf-8", "ignore"):
        conf = float(re.search(r"Orientation confidence:\s*([\d.]+)", r.stdout.decode()).group(1))
        if conf >= 2.0:
            return int(m.group(1)) % 360
    # fallback: try the four directions on a small copy and keep the one with the best word confidence
    best, best_rot = -1, 0
    small = img.copy(); small.thumbnail((1100, 1100))
    for rot in (0, 90, 180, 270):
        t = small.rotate(-rot, expand=True)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "t.png"); t.save(p)
            out = _run([p, "stdout", "-l", "eng", "--psm", "6", "tsv"]).stdout.decode("utf-8", "ignore")
        score = 0
        for line in out.split("\n")[1:]:
            c = line.split("\t")
            if len(c) >= 12 and c[11].strip() and float(c[10]) > 60 and re.search(r"[A-Za-z]{3,}", c[11]):
                score += 1
        if score > best: best, best_rot = score, rot
    return best_rot


def _skew_angle(img):
    """Small tilt of a scan in degrees (found by making the text lines as sharp as possible)."""
    g = ImageOps.autocontrast(img.convert("L")); g.thumbnail((800, 800))
    bw = g.point(lambda v: 0 if v < 140 else 255)
    best, ba = -1, 0.0
    for k in range(-16, 17):
        a = k * 0.25
        r = bw.rotate(a, resample=Image.BILINEAR, fillcolor=255)
        h = r.height; vals = list(r.resize((1, h), Image.BOX).getdata()); m = sum(vals) / h
        var = sum((v - m) ** 2 for v in vals)
        if var > best: best, ba = var, a
    return ba


class OcrPage:
    """Looks like a page: .width .height .img (upright picture) .words (list of dicts, pixel coordinates)."""
    is_ocr = True

    def __init__(self, img, words, rotation):
        self.img, self.words, self.rotation = img, words, rotation
        self.width, self.height = float(img.width), float(img.height)


def read_page(pdf_path, n, dpi=200):
    key = (pdf_path, n)
    with _LOCK:
        if key in _CACHE:
            return _CACHE[key]
        if not available():
            raise RuntimeError("This PDF is a scan (a picture) and the OCR program (Tesseract) was not found.")
        if HOOK[0]:
            try:
                HOOK[0](pdf_path, n)
            except Exception:
                pass
        with pdfplumber.open(pdf_path) as pdf:
            img = pdf.pages[n].to_image(resolution=dpi).original.convert("RGB")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "p.png")
            img.save(p)
            rot = detect_rotation(p, img)
            if rot:
                img = img.rotate(-rot, expand=True)
            try:
                sk = _skew_angle(img)
                if abs(sk) >= 0.5:
                    img = img.rotate(sk, resample=Image.BICUBIC, fillcolor=(255, 255, 255))
            except Exception:
                pass
            gray = ImageOps.autocontrast(img.convert("L"), cutoff=1)
            gray.save(p)
            out = _run([p, "stdout", "-l", LANG, "--psm", "6", "tsv"], timeout=600).stdout.decode("utf-8", "ignore")
        words = _parse_tsv(out)
        pg = OcrPage(img, words, rot)
        _CACHE[key] = pg
        return pg


_AR = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")


def join_words(words):
    """Join words that are sorted left-to-right. Runs of Arabic words are put back in right-to-left reading order."""
    out, run = [], []
    for w in words:
        t = w["text"].replace("\u200e", "").replace("\u200f", "")
        if not t: continue
        if _AR.search(t): run.append(t)
        else:
            out.extend(reversed(run)); run = []; out.append(t)
    out.extend(reversed(run))
    return " ".join(out)


def words_to_lines(words, min_tol=6.0):
    """Group words into lines (top to bottom), each line left to right."""
    if not words: return []
    hs = sorted(w["bottom"] - w["top"] for w in words)
    tol = max(min_tol, 0.6 * hs[len(hs) // 2])
    ws = sorted(words, key=lambda w: (w["top"] + w["bottom"]) / 2)
    lines, cur = [], [ws[0]]
    for w in ws[1:]:
        cy = lambda x: (x["top"] + x["bottom"]) / 2
        if abs(cy(w) - sum(cy(x) for x in cur) / len(cur)) <= tol: cur.append(w)
        else: lines.append(sorted(cur, key=lambda x: x["x0"])); cur = [w]
    lines.append(sorted(cur, key=lambda x: x["x0"]))
    return lines


def line_cells(line):
    """Split a line into cells wherever there is a wide gap."""
    if not line: return []
    cw = sorted((w["x1"] - w["x0"]) / max(1, len(w["text"])) for w in line)[len(line) // 2]
    gap = max(25, 3 * cw)
    cells, cur = [], [line[0]]
    for a, b in zip(line, line[1:]):
        if b["x0"] - a["x1"] > gap: cells.append(cur); cur = [b]
        else: cur.append(b)
    cells.append(cur)
    return [join_words(c) for c in cells]


def _parse_tsv(out):
    words = []
    for line in out.split("\n")[1:]:
        c = line.split("\t")
        if len(c) < 12 or not c[11].strip(): continue
        try: conf = float(c[10]); x, y, w, h = int(c[6]), int(c[7]), int(c[8]), int(c[9])
        except ValueError: continue
        if conf < 0: continue
        words.append(dict(x0=x, x1=x + w, top=y, bottom=y + h, text=c[11].strip(), conf=conf))
    return words


def _clean_line(s):
    return re.sub(r"\s+", " ", s.replace("\x0c", " ")).strip()


def _valid(s, kind):
    if kind == "number": return bool(re.fullmatch(r"\(?-?\d[\d,]*\.?\d*\)?-?", s))
    if kind == "date":
        m = re.fullmatch(r"(\d{1,4})[-/.](\d{1,2})[-/.](\d{1,4})", s)
        if not m: return False
        a, b, c = (int(x) for x in m.groups())
        if len(m.group(1)) == 4: return 1 <= b <= 12 and 1 <= c <= 31
        return 1 <= a <= 31 and 1 <= b <= 12
    if kind == "code": return len(s) >= 3
    return True


def read_box_ex(page, box, kind="text", arabic=False):
    """Read one small box again, enlarged, several ways. Returns (text, agreement) where agreement is 0..1:
    the share of the readings that gave the winning answer. Low agreement = the value should be checked by a person."""
    img = page.img; W, H = img.size
    x0, y0, x1, y1 = max(0, int(box[0]) - 5), max(0, int(box[1]) - 5), min(W, int(box[2]) + 5), min(H, int(box[3]) + 5)
    if x1 - x0 < 3 or y1 - y0 < 3: return "", 0.0
    c = img.crop((x0, y0, x1, y1)).convert("L")
    h = c.height
    psm = "7" if h <= 80 else "6"

    def big(f, cut, m=Image.BICUBIC):
        f = max(1, min(f, 3600 // max(1, c.width)))
        return ImageOps.expand(ImageOps.autocontrast(c.resize((c.width * f, c.height * f), m), cutoff=cut), border=24, fill=255)

    wl = {"number": "0123456789.,-()", "date": "0123456789-/.:", "code": "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-/._"}.get(kind)
    extra = ["-c", "tessedit_char_whitelist=" + wl] if wl else []
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "c.png")
        if arabic and not wl:                                  # Arabic text: one pass, words put back in reading order
            big(2, 1).save(p)
            out = _run([p, "stdout", "-l", LANG, "--psm", psm, "tsv"]).stdout.decode("utf-8", "ignore")
            return " ".join(join_words(ln) for ln in words_to_lines(_parse_tsv(out))), 1.0
        sh = lambda im: im.filter(ImageFilter.UnsharpMask(2, 150, 3))
        thr = lambda im, t: im.point(lambda v: 0 if v < t else 255)
        # the same box read in many slightly different ways; the answer most of them agree on is kept
        variants = [lambda: ImageOps.expand(c, border=24, fill=255), lambda: big(2, 1), lambda: sh(big(2, 1)), lambda: big(3, 1), lambda: big(3, 1, Image.LANCZOS),
                    lambda: sh(big(3, 1)), lambda: big(4, 1), lambda: sh(big(4, 1)), lambda: thr(big(2, 1), 150), lambda: thr(big(2, 1), 190), lambda: thr(big(3, 1), 190), lambda: thr(big(4, 1), 190)]
        answers = []
        for mk in variants:
            z = mk()
            z.save(p)
            r = _run([p, "stdout", "-l", "eng", "--psm", psm] + extra)
            s = _clean_line(r.stdout.decode("utf-8", "ignore"))
            if wl: s = s.replace(" ", "")
            if s: answers.append(s)
        total = len(variants)
    if not answers: return "", 0.0
    good = [s for s in answers if _valid(s, kind)]
    pool = good or answers                        # answers that look like what the field should hold win
    cnt = {}
    for s in pool: cnt[s] = cnt.get(s, 0) + 1
    top = max(cnt.values())
    best = max((s for s in cnt if cnt[s] == top), key=len)
    agree = top / total
    if not good and kind in ("number", "date", "code"):
        agree = min(agree, 0.3)                   # nothing looked like a valid number/date/code
    return best, agree


def read_box(page, box, kind="text", arabic=False):
    return read_box_ex(page, box, kind, arabic)[0]


def read_crop_ex(page, rect, kind="text", arabic=False):
    W, H = page.img.size
    return read_box_ex(page, (rect[0] * W, rect[1] * H, rect[2] * W, rect[3] * H), kind, arabic)


def read_crop(page, rect, kind="text", arabic=False):
    return read_crop_ex(page, rect, kind, arabic)[0]