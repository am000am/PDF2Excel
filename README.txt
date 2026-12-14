PDF to Excel
============

HOW TO MAKE THE .EXE (once, on a Windows PC with Python 3.10 or newer installed from python.org)
  1. Copy this whole folder to the Windows PC.
  2. Double-click  build_windows.bat   (a few minutes, needs internet once).
  3. Your program is  dist\PDF2Excel.exe  - one file with everything inside.
     Copy it to any Windows PC and double-click it. Nothing to install.
  (No Windows PC?  .github\workflows\build-exe.yml builds it on GitHub: put this folder in a repository,
   open Actions -> "Build Windows exe" -> Run workflow -> download "PDF2Excel".)

USING IT
  Double-click PDF2Excel.exe. Your web browser opens a page (it runs only on your own computer, no internet needed).
  Click "Quit" in the page when you are done.

  Convert tab
    Add PDFs (drag them in), put them in the order you want, press Convert. The program shows what kind of
    PDF each one is. Ready-made types: Mawani demurrage invoices, TAS appointment invoices, statements of account (SOA).
    Any PDF it does not know is saved as plain text only (scans are read with OCR).

  Teach a new PDF tab
    1. Choose one example PDF.
    2. Draw a box around each value you want in Excel and name it (text / number / date; tick "total" for a sum row).
       Draw a box around a table of lines, click between the columns, and name the columns.
       Draw a box around text that is always the same on this kind of PDF (a title, a label): this is how the
       program will recognise the same kind of PDF next time. Mark at least one.
    3. Test on this example, give it a name, Save.
    From then on, Convert recognises that kind of PDF by itself and writes one Excel file for it.

  My PDF types tab
    Lists what you taught. Export / import a type to move it to another PC, or delete it.
    Types are stored in the "templates" folder next to PDF2Excel.exe.

SCANNED PDFs (pictures of pages, even sideways or upside-down)
  The program turns each page upright by itself and reads it with OCR (English + Arabic). It takes about 5-15 seconds
  per page. OCR is not perfect: it can misread a digit (for example 47.00 as 47.09), so always compare numbers
  with the scan. Taught types also work on scans, but a scan that is shifted or tilted can move a value out of its box.
  The build script installs Tesseract OCR with winget and packs it inside the exe.

LIMITS
  - A taught type reads the same places on the page, so it works for PDFs with the same layout.
    A PDF with a different layout is a new type: teach it too.
  - Arabic text is put back in reading order automatically; check Arabic fields on your first test.

RUN WITHOUT BUILDING (any computer with Python):
  pip install pdfplumber openpyxl
  python app.py


EDITING A SAVED PDF TYPE AND ARRANGING THE EXCEL
------------------------------------------------
* "My PDF types" tab -> Edit: opens the type in the Teach tab together with the
  example PDF saved with it. (Types without a saved example ask you to choose one.)
* Click the pencil next to any item to rename it, change its type/total, or redraw
  its box. Click a box on the page to select it. Table: edit column names, or
  "Redraw box and column lines" (names are kept).
* "Order of the columns in Excel": use the arrows to reorder; untick "show" to
  leave a column out. Fields and table columns can be mixed in any order.
* Layout: one row per PDF (per table line), or one block per PDF
  (name | value rows, table underneath).
* Save: keeps the same type; if you change the name, the old name is replaced.

LOGOS / PICTURES AS "FIXED TEXT"
--------------------------------
If you box a logo or other picture as an identifier, the program remembers how it
looks and recognises the same picture in the same place next time. Draw the box
fairly tight around the logo.


SHIFTED PDFs, SCANS, SAVE AS (new)
----------------------------------
* Mark 2-3 "fixed text / logo" identifiers in different places. When a PDF of that type is
  a little shifted (different scan, margins) the program finds the identifiers on it and moves
  all your boxes by the same amount, so the right values are read. Types saved before this
  update get this when you open them (Edit) and save again with their example PDF.
* Scans: every marked box is re-read enlarged, 12 ways, and the answer most readings agree on
  is kept. Choose the right field type: Number / Date / Code (letters+digits, e.g. an invoice
  number) only allow the characters that type can hold, which removes most mistakes.
  Scan at 300 dpi if you can; faint or tilted scans are still the weak point - check key numbers.
* Convert tab: each result has a file-name box and "Save as..." (choose folder and name).
