@echo off
REM ==========================================================
REM  RadioProc - build Windows .exe (PyInstaller) + installer (Inno Setup)
REM  Requisiti: Python 3.12 64-bit (py launcher). Inno Setup 6 opzionale.
REM ==========================================================
setlocal
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe (
  echo [1/4] Creo ambiente virtuale...
  py -3.12 -m venv .venv || py -m venv .venv || goto :err
)
echo [2/4] Installo dipendenze...
.venv\Scripts\python.exe -m pip install --upgrade pip >nul
.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt || goto :err

echo [3/4] Test DSP (multibanda, LUFS, true-peak)...
.venv\Scripts\python.exe -m pytest -q tests || goto :err

echo [4/4] Compilo RadioProcessor.exe...
.venv\Scripts\pyinstaller.exe --noconfirm --clean radioproc.spec || goto :err
echo.
echo  OK: dist\RadioProcessor\RadioProcessor.exe

set ISCC="%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist %ISCC% (
  echo Creo installer con Inno Setup...
  %ISCC% installer\RadioProcessor.iss || goto :err
  echo  OK: installer\Output\RadioProcessor-Setup.exe
) else (
  echo Inno Setup 6 non trovato: salto l'installer. Scaricalo da https://jrsoftware.org/isdl.php
)
pause
exit /b 0

:err
echo.
echo  ERRORE durante la build. Controlla i messaggi sopra.
pause
exit /b 1
