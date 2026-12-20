"""
Phase 2 — Visual review package generator.
Renders each invoice page side-by-side with OCR outputs from all three engines.
Saves PNG composites to phase2/visual_review/ for human ground-truth annotation.
"""
import os, sys, io, subprocess, tempfile, json, textwrap
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

import pdfplumber, numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

BASE      = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BENCH_DIR = os.path.join(BASE, "benchmark")
INV_DIR   = os.path.join(BENCH_DIR, "invoices")
RES_DIR   = os.path.join(BENCH_DIR, "results")
VR_DIR    = os.path.join(BASE, "phase2", "visual_review")
TESS_EXE  = os.path.join(BASE, "tesseract_bundle", "tesseract.exe")
TESS_DATA = os.path.join(BASE, "tesseract_bundle", "tessdata")
os.environ["TESSDATA_PREFIX"] = TESS_DATA

INVOICES = [
    "inv_02_arabic_scanned_A.pdf",
    "inv_03_arabic_scanned_B.pdf",
    "inv_04_arabic_scanned_C.pdf",
    "inv_05_arabic_scanned_D.pdf",
    "inv_06_arabic_scanned_E.pdf",
]


def get_font(size=18):
    for name in ["arial.ttf", "ArialUni.ttf", "DejaVuSans.ttf",
                 "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/calibri.ttf"]:
        try: return ImageFont.truetype(name, size)
        except Exception: pass
    return ImageFont.load_default()


def render_text_panel(text, width=600, engine_label="", bg=(245, 250, 255)):
    """Render OCR text into a fixed-width PIL image panel."""
    font = get_font(14)
    label_font = get_font(16)
    # Wrap text
    lines = []
    for raw_line in text.split("\n"):
        wrapped = textwrap.wrap(raw_line, width=70) if raw_line.strip() else [""]
        lines.extend(wrapped)
    line_h = 18
    panel_h = max(300, len(lines) * line_h + 50)
    panel = Image.new("RGB", (width, panel_h), bg)
    draw = ImageDraw.Draw(panel)
    # Header bar
    draw.rectangle([0, 0, width, 30], fill=(40, 80, 140))
    draw.text((8, 6), engine_label, fill=(255, 255, 255), font=label_font)
    # Text lines
    y = 36
    for line in lines[:int((panel_h - 50) / line_h)]:
        try:
            draw.text((6, y), line, fill=(30, 30, 30), font=font)
        except Exception:
            draw.text((6, y), line.encode("ascii", "replace").decode(), fill=(30, 30, 30), font=font)
        y += line_h
    return panel


def stitch_review_page(page_img, tess_text, paddle_en_text, paddle_ar_text,
                        inv_name, page_num):
    """Create a composite review image: original page + 3 OCR panels."""
    W_PAGE = 500
    W_TEXT = 580
    # Resize page to fixed width
    ratio = W_PAGE / page_img.width
    new_h = int(page_img.height * ratio)
    page_thumb = page_img.resize((W_PAGE, new_h), Image.LANCZOS)

    # Text panels — match height of page
    tess_panel = render_text_panel(tess_text,   W_TEXT, "Tesseract eng+ara", (248, 252, 248))
    pen_panel  = render_text_panel(paddle_en_text, W_TEXT, "PaddleOCR English",  (248, 248, 255))
    par_panel  = render_text_panel(paddle_ar_text, W_TEXT, "PaddleOCR Arabic",   (255, 252, 245))

    # Normalise heights
    max_h = max(new_h, tess_panel.height, pen_panel.height, par_panel.height)
    def pad(img, target_h, bg=(255,255,255)):
        if img.height >= target_h: return img
        padded = Image.new("RGB", (img.width, target_h), bg)
        padded.paste(img, (0, 0))
        return padded

    page_thumb  = pad(page_thumb, max_h)
    tess_panel  = pad(tess_panel, max_h)
    pen_panel   = pad(pen_panel,  max_h)
    par_panel   = pad(par_panel,  max_h)

    # Title bar
    title_h = 36
    total_w = W_PAGE + W_TEXT * 3 + 6  # 2px separator each
    composite = Image.new("RGB", (total_w, max_h + title_h), (220, 230, 245))
    draw = ImageDraw.Draw(composite)
    draw.rectangle([0, 0, total_w, title_h], fill=(20, 60, 120))
    title = f"  {inv_name}  —  Page {page_num}  |  VISUAL REVIEW — add correct text as ground truth"
    draw.text((8, 8), title, fill=(255, 255, 200), font=get_font(16))

    # Paste panels
    x = 0
    for panel in [page_thumb, tess_panel, pen_panel, par_panel]:
        composite.paste(panel, (x, title_h))
        x += panel.width + 2

    return composite


def tess_ocr(img: Image.Image) -> str:
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "page.png")
        ImageOps.autocontrast(img.convert("L"), cutoff=1).save(p)
        r = subprocess.run(
            [TESS_EXE, p, "stdout", "-l", "eng+ara", "--psm", "6", "--oem", "1"],
            capture_output=True, timeout=180
        )
        return r.stdout.decode("utf-8", "ignore").strip()


def paddle_ocr(img: Image.Image, lang: str) -> str:
    from paddleocr import PaddleOCR
    if not hasattr(paddle_ocr, "_cache"):
        paddle_ocr._cache = {}
    if lang not in paddle_ocr._cache:
        paddle_ocr._cache[lang] = PaddleOCR(use_angle_cls=False, lang=lang,
                                              use_gpu=False, show_log=False)
    ocr = paddle_ocr._cache[lang]
    result = ocr.ocr(np.array(img.convert("RGB")), cls=False)
    lines = []
    if result and result[0]:
        for line in result[0]:
            if line and len(line) >= 2:
                txt = line[1][0] if isinstance(line[1], (list, tuple)) else str(line[1])
                conf = round(float(line[1][1]), 3) if isinstance(line[1], (list, tuple)) else 0.0
                lines.append(f"[{conf:.2f}] {txt}")
    return "\n".join(lines)


def main():
    print("Phase 2 — Generating visual review package")
    print("="*55)
    summary = []

    for inv_name in INVOICES:
        path = os.path.join(INV_DIR, inv_name)
        if not os.path.exists(path):
            print(f"  SKIP (not found): {inv_name}")
            continue
        stem = os.path.splitext(inv_name)[0]
        with pdfplumber.open(path) as pdf:
            total_pages = len(pdf.pages)
            # Only page 1 for initial visual review (most informative)
            test_pages = [0]
            print(f"\n  {inv_name} ({total_pages} pages) — reviewing page 1")

        for pg_idx in test_pages:
            print(f"    Rendering page {pg_idx+1}...")
            with pdfplumber.open(path) as pdf:
                img = pdf.pages[pg_idx].to_image(resolution=200).original.convert("RGB")
            print(f"    Image: {img.size[0]}×{img.size[1]} px")

            print("    OCR: Tesseract...", end=" ", flush=True)
            tess_txt = tess_ocr(img)
            print(f"{len(tess_txt)} chars")

            print("    OCR: PaddleOCR en...", end=" ", flush=True)
            pen_txt = paddle_ocr(img, "en")
            print(f"{len(pen_txt)} chars")

            print("    OCR: PaddleOCR ar...", end=" ", flush=True)
            par_txt = paddle_ocr(img, "ar")
            print(f"{len(par_txt)} chars")

            # Save individual text files
            for eng, txt in [("tesseract", tess_txt), ("paddleocr_en", pen_txt),
                              ("paddleocr_ar", par_txt)]:
                txt_path = os.path.join(VR_DIR, f"{stem}_p{pg_idx+1:02d}_{eng}_review.txt")
                with open(txt_path, "w", encoding="utf-8") as f:
                    f.write(f"# Invoice: {inv_name}  Page: {pg_idx+1}\n")
                    f.write(f"# Engine: {eng}\n")
                    f.write(f"# TO ANNOTATE: compare against the page image and correct below\n\n")
                    f.write(txt)

            # Save original page as PNG
            img_path = os.path.join(VR_DIR, f"{stem}_p{pg_idx+1:02d}_original.png")
            thumb = img.copy()
            thumb.thumbnail((900, 1200))
            thumb.save(img_path)
            print(f"    Saved: {os.path.basename(img_path)}")

            # Create composite review image
            composite = stitch_review_page(img, tess_txt, pen_txt, par_txt,
                                            inv_name, pg_idx + 1)
            comp_path = os.path.join(VR_DIR, f"{stem}_p{pg_idx+1:02d}_REVIEW.png")
            composite.save(comp_path)
            print(f"    Saved composite: {os.path.basename(comp_path)}")

            summary.append({
                "invoice": inv_name, "page": pg_idx + 1,
                "image_px": f"{img.size[0]}×{img.size[1]}",
                "tess_chars": len(tess_txt),
                "paddle_en_chars": len(pen_txt),
                "paddle_ar_chars": len(par_txt),
                "review_image": os.path.basename(comp_path)
            })

    # Write summary JSON
    summary_path = os.path.join(VR_DIR, "review_package_summary.json")
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print(f"\nVisual review package complete.")
    print(f"Directory: {VR_DIR}")
    print(f"Files generated:")
    for f in sorted(os.listdir(VR_DIR)):
        size = os.path.getsize(os.path.join(VR_DIR, f))
        print(f"  {f} ({round(size/1024)}KB)")
    print(f"\nTo annotate:")
    print(f"  1. Open each *_REVIEW.png image.")
    print(f"  2. Compare page image against OCR panels.")
    print(f"  3. Edit the matching *_tesseract_review.txt with correct text.")
    print(f"  4. Save as phase2/ground_truth/<stem>_p01_gt.txt")


if __name__ == "__main__":
    main()
