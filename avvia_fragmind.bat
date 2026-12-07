@echo off
setlocal
cd /d "%~dp0"

if /I "%~1"=="--self-test" goto console
if /I "%~1"=="--version" goto console

if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" main.py %*
    exit /b 0
)
if exist ".venv\Scripts\python.exe" (
    start "" ".venv\Scripts\python.exe" main.py %*
    exit /b 0
)
where py >nul 2>nul
if not errorlevel 1 (
    start "" pyw -3.11 main.py %*
    exit /b 0
)
where pythonw >nul 2>nul
if not errorlevel 1 (
    start "" pythonw main.py %*
    exit /b 0
)
echo Impossibile trovare Python. Esegui prima installa_fragmind.bat.
pause
exit /b 1

:console
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" main.py %*
    exit /b %errorlevel%
)
where py >nul 2>nul
if not errorlevel 1 (
    py -3.11 main.py %*
    exit /b %errorlevel%
)
python main.py %*
exit /b %errorlevel%
