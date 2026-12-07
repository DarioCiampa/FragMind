@echo off
setlocal
cd /d "%~dp0"
echo Creazione dell'ambiente Python per FRAGMIND...
where py >nul 2>nul
if not errorlevel 1 (
    py -3.11 -m venv .venv
    if errorlevel 1 (
        echo Python 3.11 non trovato tramite py; provo il Python disponibile...
        py -m venv .venv
    )
) else (
    python -m venv .venv
)
if errorlevel 1 (
    echo Errore nella creazione dell'ambiente. Installa Python 3.11 o successivo.
    pause
    exit /b 1
)
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo Errore durante l'installazione delle dipendenze.
    pause
    exit /b 1
)
echo.
echo Installazione completata. Avvia con avvia_fragmind.bat oppure:
echo   .venv\Scripts\python.exe main.py
pause
