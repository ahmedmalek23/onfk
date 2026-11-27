@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === بناء ملف واحد: ONEFD_Manager.exe ===
python -m venv .buildenv
call .buildenv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install pyinstaller==5.13.2
pyinstaller --noconfirm --clean --onefile --windowed --name "ONEFD_Manager" ^
  --hidden-import PyQt5.QtSvg --hidden-import PyQt5.sip ^
  --collect-all pdfplumber --collect-all pdfminer --collect-submodules selenium ^
  main.py
echo.
echo تم! الملف: dist\ONEFD_Manager.exe  (ملف واحد؛ بياناته تُحفظ بجانبه)
pause
