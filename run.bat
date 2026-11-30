@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"
title Unit 600 Process Data Program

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

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Creating virtual environment .venv ...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Could not create virtual environment.
        pause
        exit /b 1
    )
)

call ".venv\Scripts\activate.bat"

echo [2/4] Installing requirements ...
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r requirements.txt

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

if "!DATAFOLDER!"=="" (
    echo [WARN] No folder entered - starting dashboard only.
    goto :start_server
)

echo [3/4] Ingesting process data AND process documents from:
echo       "!DATAFOLDER!"
python -m u600 --db "%DB%" ingest "!DATAFOLDER!"
if errorlevel 1 (
    echo [ERROR] Ingest failed - see messages above.
    pause
    exit /b 1
)

:start_server
set "U600_DATA_ROOT=!DATAFOLDER!"
echo [4/4] Starting dashboard on http://127.0.0.1:8000 ...
start "" http://127.0.0.1:8000
python -m u600 --db "%DB%" serve
pause
