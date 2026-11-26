@echo off
rem Builds dist\Loomian Trainer Bot.exe on this PC (Python + Tesseract needed only to BUILD;
rem the exe itself needs neither). The same build also runs on GitHub for each version tag.
setlocal
cd /d "%~dp0"
title Build Loomian Trainer Bot.exe

set "PY="
for %%V in (3.12 3.13 3.14 3.15) do (
  if not defined PY (
    py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
  )
)
if not defined PY (
  echo Python 3.12 or newer was not found. Install it from https://www.python.org/downloads/
  pause
  exit /b 1
)
echo Using %PY%

if not exist ".build-venv\Scripts\python.exe" (
  %PY% -m venv .build-venv || goto failed
)
set "VPY=%~dp0.build-venv\Scripts\python.exe"
"%VPY%" -m pip install --disable-pip-version-check -q -r requirements.txt "pyinstaller>=6,<7" || goto failed

if not exist "C:\Program Files\Tesseract-OCR\tesseract.exe" (
  echo.
  echo Tesseract OCR is not installed. Install the 64-bit version from
  echo https://github.com/UB-Mannheim/tesseract/wiki
  echo then run this again.
  pause
  exit /b 1
)
"%VPY%" tools\copy_tesseract.py "C:\Program Files\Tesseract-OCR" || goto failed

"%VPY%" -m PyInstaller --noconfirm --clean --distpath dist --workpath build packaging\LoomianTrainerBot.spec || goto failed
echo.
echo Done: dist\Loomian Trainer Bot.exe
start "" explorer "%~dp0dist"
exit /b 0

:failed
echo.
echo The build failed - see the messages above.
pause
exit /b 1
