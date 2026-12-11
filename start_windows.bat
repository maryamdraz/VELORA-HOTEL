@echo off
setlocal
cd /d "%~dp0"
echo ==========================================
echo        VELORA HOTEL MANAGEMENT SYSTEM
echo ==========================================
where py >nul 2>nul
if %errorlevel%==0 (
    set PYTHON=py -3
) else (
    set PYTHON=python
)
if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating Python virtual environment...
    %PYTHON% -m venv .venv
    if errorlevel 1 goto error
)
echo [2/3] Installing required packages...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto error
echo [3/3] Starting VELORA...
echo Open this address in your browser: http://127.0.0.1:5000
".venv\Scripts\python.exe" app.py
goto end
:error
echo.
echo Setup failed. Make sure Python 3.10 or newer is installed and internet is available for the first package installation.
pause
:end
endlocal
