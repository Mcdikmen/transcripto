@echo off
setlocal
cd /d "%~dp0"
echo === Transcripto setup ===

rem Pick a Python 3.11+ interpreter (tomllib is required).
set "PY="
where py >nul 2>nul && py -3 -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul && set "PY=py -3"
if not defined PY (
    where python >nul 2>nul && python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo Python 3.11 or newer is required: https://www.python.org/downloads/
    goto :fail
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    %PY% -m venv .venv || goto :fail
)
set "VPY=.venv\Scripts\python.exe"

"%VPY%" -m pip install --upgrade pip || goto :fail
"%VPY%" -m pip install -r requirements.txt || goto :fail

where nvidia-smi >nul 2>nul
if %errorlevel%==0 (
    echo NVIDIA GPU detected - installing CUDA libraries...
    "%VPY%" -m pip install -r requirements-gpu.txt || goto :fail
) else (
    echo No NVIDIA GPU detected - transcription will run on the CPU.
)

"%VPY%" -m transcripto --download-model || goto :fail
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\create_shortcuts.ps1" || goto :fail

echo.
echo Done. Start Transcripto from the desktop or Start menu shortcut.
pause
exit /b 0

:fail
echo.
echo Setup failed. See the messages above.
pause
exit /b 1
