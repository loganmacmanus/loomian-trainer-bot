@echo off
rem Loomian Legacy trainer bot launcher: sets itself up on first run, then opens the window.
setlocal
cd /d "%~dp0"
if exist "run.py" goto have_files
echo.
echo Unzip the whole folder first, then run start.bat from inside it.
echo.
pause
exit /b 1

:have_files
title Loomian trainer bot

set "PY="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
if not errorlevel 1 set "PY=py -3"
if defined PY goto have_python
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
if not errorlevel 1 set "PY=python"
if defined PY goto have_python
echo.
echo Python 3.10 or newer was not found.
echo Install it from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH" on the first installer screen.
echo Then double-click start.bat again.
echo.
pause
exit /b 1

:have_python
if exist ".venv\Scripts\python.exe" goto have_venv
echo First run: setting up, this takes a minute or two...
%PY% -m venv .venv
if errorlevel 1 goto venv_failed

:have_venv
set "VPY=%~dp0.venv\Scripts\python.exe"
fc /b "requirements.txt" ".venv\requirements.installed" >nul 2>&1
if not errorlevel 1 goto run
echo Installing the packages the bot needs...
"%VPY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto pip_failed
copy /y "requirements.txt" ".venv\requirements.installed" >nul

:run
echo Starting the bot window. Keep this black window open while the bot runs.
"%VPY%" run.py
if errorlevel 1 goto crashed
exit /b 0

:crashed
echo.
echo The bot closed with an error - see the messages above.
pause
exit /b 1

:venv_failed
echo.
echo Could not create the .venv folder. Make sure this folder is not read-only
echo and that Python was installed with its default options.
pause
exit /b 1

:pip_failed
echo.
echo Installing packages failed - see the messages above.
echo Check your internet connection and try again. If it keeps failing, delete the
echo .venv folder next to start.bat and install Python 3.12 or 3.13.
pause
exit /b 1
