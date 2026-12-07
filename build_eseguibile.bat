@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Ambiente .venv assente. Esegui prima installa_fragmind.bat.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -m pip install -r requirements-dev.txt
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m PyInstaller --clean --noconfirm fragmind.spec
if errorlevel 1 goto fail
rem Copia README, LICENSE, CHANGELOG, CITATION e docs nella radice del pacchetto:
rem PyInstaller li mette solo in _internal\. Lo ZIP di release usa lo stesso script.
".venv\Scripts\python.exe" package_release.py --build-dir "dist\FRAGMIND"
if errorlevel 1 goto fail
echo.
echo Build completata: dist\FRAGMIND\FRAGMIND.exe
echo Per lo ZIP: python package_release.py --zip "release\FRAGMIND_v2.1.0_windows_x64.zip" --sha256
pause
exit /b 0
:fail
echo.
echo Build fallita.
pause
exit /b 1
