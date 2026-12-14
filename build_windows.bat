@echo off
REM ===== Builds PDF2Excel.exe (run this ONCE on a Windows PC that has Python 3.10 or newer installed) =====
REM It also puts the Tesseract OCR program (English + Arabic) inside the exe so scanned PDFs can be read.
cd /d "%~dp0"

REM ---- 1. Tesseract OCR: install if missing, then copy the needed files into tesseract_bundle ----
if exist tesseract_bundle\tesseract.exe goto :have_bundle
set "TESS=C:\Program Files\Tesseract-OCR"
if not exist "%TESS%\tesseract.exe" (
  echo Installing Tesseract OCR with winget...
  winget install -e --id UB-Mannheim.TesseractOCR --accept-source-agreements --accept-package-agreements
)
if not exist "%TESS%\tesseract.exe" (
  echo.
  echo Could not install Tesseract automatically. Install it from https://github.com/UB-Mannheim/tesseract/wiki
  echo then run this file again.
  pause & exit /b 1
)
mkdir tesseract_bundle\tessdata 2>nul
copy /y "%TESS%\tesseract.exe" tesseract_bundle\ >nul
copy /y "%TESS%\*.dll" tesseract_bundle\ >nul
xcopy /e /i /y "%TESS%\tessdata\configs" tesseract_bundle\tessdata\configs >nul
for %%L in (eng ara osd) do (
  curl -L -f -o tesseract_bundle\tessdata\%%L.traineddata https://github.com/tesseract-ocr/tessdata_fast/raw/main/%%L.traineddata || goto :err
)
:have_bundle

REM ---- 2. Find a real Python (the Microsoft Store "python" shortcut does not count) ----
set "PY="
py -3 -c "import sys" >nul 2>&1 && set "PY=py -3"
if not defined PY ( python -c "import sys" >nul 2>&1 && set "PY=python" )
if not defined PY (
  echo Python is not installed. Installing Python 3.12 with winget...
  winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
  echo.
  echo Python was just installed. CLOSE this window, then double-click build_windows.bat again.
  echo If that still says Python was not found, install it from https://www.python.org/downloads/
  echo and TICK "Add python.exe to PATH" on the first screen of the installer.
  pause & exit /b 1
)

REM ---- 3. Python environment + exe ----
%PY% -m venv venv || goto :err
call venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt || goto :err
pyinstaller --noconfirm --clean --onefile --windowed --name PDF2Excel ^
  --add-data "ui.html;." --add-data "tesseract_bundle;tesseract" ^
  --collect-all pdfminer --collect-all pdfplumber --collect-all openpyxl ^
  --collect-all pypdfium2 --collect-all pypdfium2_raw app.py || goto :err
echo.
echo ============================================================
echo  DONE.  Your program is:  dist\PDF2Excel.exe
echo  Copy that single file to any Windows PC - nothing to install.
echo ============================================================
pause
exit /b 0
:err
echo.
echo Build failed - see the messages above.
pause
exit /b 1
