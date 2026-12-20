@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "app=%~dp0..\GingerKitten\dist\GingerKitten"
if exist ".local-kitten-paths" if exist "%app%\data\" set "GINGERKITTEN_DATA_DIR=%app%\data"
set "py=.venv\Scripts\pythonw.exe"
if exist ".local-kitten-paths" if not exist "%py%" set "py=..\GingerKitten\.venv\Scripts\pythonw.exe"
if not exist "%py%" (
    echo Cannot find the GingerKitten Python environment. See README.md for setup.
    goto error
)
if not exist "main_kitten.py" (
    echo Keep this launcher beside main_kitten.py.
    goto error
)
start "" "%py%" "main_kitten.py"
if errorlevel 1 goto error
exit /b 0
:error
pause
exit /b 1
