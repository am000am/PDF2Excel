import pdfplumber, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
path = r"c:\Users\LENOVO\Desktop\PDF2Excel\benchmark\invoices\inv_01_mixed_summary.pdf"
with pdfplumber.open(path) as pdf:
    pg = pdf.pages[0]
    print(f"Chars: {len(pg.chars)}")
    print(f"Text: {repr((pg.extract_text(x_tolerance=1) or '')[:200])}")
    print(f"Width/Height: {pg.width} / {pg.height}")