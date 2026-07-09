@echo off
echo ================================================
echo   DataClean Pro - Startup Script
echo ================================================
echo.

REM Try to use the existing venv if it exists
if exist venv\Scripts\activate.bat (
    echo [INFO] Using existing virtual environment...
    call venv\Scripts\activate.bat
) else (
    echo [1/3] Creating virtual environment...
    C:\Users\gokil\.local\bin\python3.11.exe -m venv venv
    if errorlevel 1 (
        echo ERROR: Python 3.11 not found at expected location.
        echo Please run: python -m venv venv  then  pip install -r requirements.txt
        pause
        exit /b 1
    )
    call venv\Scripts\activate.bat
    echo [2/3] Installing dependencies...
    pip install -r requirements.txt
)

echo.
echo [3/3] Starting Flask server...
echo.
echo ================================================
echo   App running at: http://127.0.0.1:5000
echo   Press Ctrl+C to stop the server
echo ================================================
echo.
start "" "http://127.0.0.1:5000"
python app.py
pause
