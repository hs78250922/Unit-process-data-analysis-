@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"
title Unit 600 Process Data Program
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

REM ============================================================
REM  Unit 600 Process Data Program - Windows launcher
REM  Usage:
REM    run.bat                          -> asks for folders, then ingests and starts
REM    run.bat "C:\path\to\data u600"   -> ingest folder, then start
REM    run.bat serve                    -> start dashboard only (no ingest)
REM ============================================================

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python not found. Install Python 3.10+ from python.org
    pause
    exit /b 1
)

python -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
if errorlevel 1 (
    for /f "tokens=*" %%V in ('python -c "import sys; print(sys.version)"') do echo [ERROR] Python too old: %%V
    echo         This program needs Python 3.10 or newer.
    echo         نسخهٔ پایتون قدیمی است — Python 3.10 یا جدیدتر از python.org نصب کنید.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/5] Creating virtual environment .venv ...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Could not create virtual environment.
        pause
        exit /b 1
    )
)

call ".venv\Scripts\activate.bat"

python -c "import pandas, duckdb, fastapi, uvicorn, openpyxl" >nul 2>nul
if errorlevel 1 (
    echo [2/5] Installing requirements - this can take a few minutes ...
    python -m pip install --upgrade pip
    if errorlevel 1 (
        echo [ERROR] pip itself failed to upgrade - check internet connection.
        pause
        exit /b 1
    )
    python -m pip install -r requirements.txt
    if errorlevel 1 (
        echo.
        echo [ERROR] Library installation FAILED - read the red/error lines above.
        echo         نصب کتابخانه‌ها ناموفق بود — متن خطای بالای همین پیام را کپی و ارسال کنید.
        echo         Common causes: no internet, company proxy, or old Python version.
        echo.
        pause
        exit /b 1
    )
) else (
    echo [2/5] Libraries already installed - skipping pip.
)

python -c "import pandas, duckdb, fastapi, uvicorn, openpyxl" >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Libraries still missing after installation - send the messages above.
    pause
    exit /b 1
)

set "DB=db\unit600.duckdb"
set "DATAFOLDER=%~1"

if /i "%~1"=="serve" (
    set "DATAFOLDER="
    goto :start_server
)

if "%DATAFOLDER%"=="" (
    echo.
    echo Enter the data folder path (DCS, energy parquet, equipment Excel, LAB).
    echo The process documents (kb.json, PDF, Word, MD) are read automatically
    echo if they are inside the same folder.
    set /p "DATAFOLDER=Data folder path [e.g. C:\Users\hossein\Desktop\data u600]: "
)

if defined DATAFOLDER set "DATAFOLDER=!DATAFOLDER:"=!"

if "!DATAFOLDER!"=="" (
    echo [WARN] No folder entered - starting dashboard only.
    goto :start_server
)

if not exist "!DATAFOLDER!\" (
    echo [WARN] Folder not found: "!DATAFOLDER!" - starting dashboard only.
    goto :start_server
)

echo [3/5] Ingesting process data AND process documents from:
echo       "!DATAFOLDER!"
python -m u600 --db "%DB%" ingest "!DATAFOLDER!"
if errorlevel 1 (
    echo [ERROR] Ingest failed - see messages above.
    pause
    exit /b 1
)

:start_server
set "U600_DATA_ROOT=!DATAFOLDER!"
netstat -ano | findstr /r /c:":8000 .*LISTENING" >nul 2>nul
if not errorlevel 1 (
    echo [WARN] Port 8000 is already in use - another instance is running.
    choice /c YN /m "Kill old instance and continue? [Y/N]"
    if errorlevel 2 goto :open_browser
    for /f "tokens=5" %%P in ('netstat -ano ^| findstr /r /c:":8000 .*LISTENING"') do taskkill /F /PID %%P >nul 2>nul
)

echo [4/5] Starting dashboard on http://127.0.0.1:8000 ...

:open_browser
start "" http://127.0.0.1:8000
python -m u600 --db "%DB%" serve
if errorlevel 1 (
    echo.
    echo [ERROR] The server stopped unexpectedly - copy the messages above.
)

echo [5/5] Server stopped.
pause
