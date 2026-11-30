@echo off
setlocal
cd /d "%~dp0"
title Unit 600 Process Data Program

REM ============================================================
REM  Unit 600 Process Data Program - Windows launcher
REM  Usage:
REM    run.bat                      -> start dashboard + API
REM    run.bat "C:\path\to\data u600" -> ingest folder, then start
REM ============================================================

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python not found. Install Python 3.10+ from python.org
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating virtual environment .venv ...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Could not create virtual environment.
        pause
        exit /b 1
    )
)

call ".venv\Scripts\activate.bat"

echo [2/3] Installing requirements ...
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r requirements.txt

set "DB=db\unit600.duckdb"

if "%~1"=="" (
    echo [3/3] Starting dashboard on http://127.0.0.1:8000 ...
    start "" http://127.0.0.1:8000
    python -m u600 --db "%DB%" serve
) else (
    echo [3/3] Ingesting data from "%~1" ...
    python -m u600 --db "%DB%" ingest "%~1"
    echo Ingest finished. Starting dashboard on http://127.0.0.1:8000 ...
    start "" http://127.0.0.1:8000
    python -m u600 --db "%DB%" serve
)

pause
