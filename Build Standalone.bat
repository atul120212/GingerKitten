@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "builder=.venv\Scripts\python.exe"
if exist ".local-kitten-paths" if not exist "%builder%" if exist "..\GingerKitten\.venv\Scripts\python.exe" set "builder=..\GingerKitten\.venv\Scripts\python.exe"
if not exist "%builder%" (
    py -3.12 -m venv .venv
    if errorlevel 1 goto failed
)
"%builder%" -m pip install --quiet -r requirements.txt pyinstaller --disable-pip-version-check
if errorlevel 1 goto failed
"%builder%" build_single.py
if errorlevel 1 goto failed
echo Ready to share: standalone\GingerKitten.exe
if /i "%~1"=="--no-pause" exit /b 0
pause
exit /b 0
:failed
echo Build failed. Check the messages above and ensure 64-bit Python 3.12 is installed.
if /i "%~1"=="--no-pause" exit /b 1
pause
exit /b 1
