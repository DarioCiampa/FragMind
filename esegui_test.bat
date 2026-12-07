@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Ambiente .venv assente. Esegui prima installa_fragmind.bat.
    pause
    exit /b 1
)
set MPLBACKEND=Agg
".venv\Scripts\python.exe" -m pytest -q
if errorlevel 1 goto fail
".venv\Scripts\python.exe" main.py --self-test --self-test-report selftest_report.json
if errorlevel 1 goto fail
echo.
echo Tutti i test sono terminati con successo.
pause
exit /b 0
:fail
echo.
echo Test falliti. Controlla l'output sopra.
pause
exit /b 1
