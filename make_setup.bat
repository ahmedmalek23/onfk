@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === إنشاء mysetup.exe بنقرة واحدة ===
python --version || (echo ثبّت Python 3.8 وفعّل Add to PATH & pause & exit /b)
python -m venv .buildenv
call .buildenv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install pyinstaller==5.13.2
pyinstaller --noconfirm --clean --onedir --windowed --name "ONEFD_Manager" ^
  --hidden-import PyQt5.QtSvg --hidden-import PyQt5.sip ^
  --collect-all pdfplumber --collect-all pdfminer --collect-submodules selenium main.py
if errorlevel 1 (echo فشل البناء & pause & exit /b)
if exist pack rd /s /q pack
mkdir pack
copy setup_kit\* pack\ >nul
cd dist
python -m zipfile -c ..\pack\payload.zip ONEFD_Manager
cd ..\pack
(
echo [Version]
echo Class=IEXPRESS
echo SEDVersion=3
echo [Options]
echo PackagePurpose=InstallApp
echo ShowInstallProgramWindow=0
echo HideExtractAnimation=0
echo UseLongFileName=1
echo InsideCompressed=0
echo CAB_FixedSize=0
echo CAB_ResvCodeSigning=0
echo RebootMode=N
echo InstallPrompt=
echo DisplayLicense=
echo FinishMessage=
echo TargetName=%CD%\..\mysetup.exe
echo FriendlyName=ONEFD Manager Setup
echo AppLaunched=cmd /c install.bat
echo PostInstallCmd=^<None^>
echo AdminQuietInstCmd=
echo UserQuietInstCmd=
echo SourceFiles=SourceFiles
echo [SourceFiles]
echo SourceFiles0=%CD%\
echo [SourceFiles0]
echo %%FILE0%%=
echo %%FILE1%%=
echo %%FILE2%%=
echo %%FILE3%%=
echo [Strings]
echo FILE0="payload.zip"
echo FILE1="unzip.vbs"
echo FILE2="shortcut.vbs"
echo FILE3="install.bat"
) > setup.sed
iexpress /N /Q setup.sed
cd ..
echo.
if exist mysetup.exe (echo تم! الملف: mysetup.exe — انسخه لأي جهاز وشغّله للتثبيت) else (echo لم يُنشأ mysetup.exe)
pause
