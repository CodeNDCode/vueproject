@echo off
title Google SCANN Project Launcher
color 0A

REM =====================================================
REM  Google SCANN Audio Project - Service Launcher
REM  Author: Sweetheart 💙
REM  Description: Starts all backend services with one click
REM =====================================================

REM Path to your Python executable
SET PYEXE="C:\Users\ASUS\AppData\Local\Programs\Python\Python313\python.exe"

REM Project directory
cd /d "D:\WebDev Projects\Google_SCANN_audio"

REM Optional: Activate venv if you use one
IF EXIST ".venv\Scripts\activate.bat" (
    echo Activating virtual environment...
    call .venv\Scripts\activate.bat
)

REM Run the launcher script (adjust path if it's in tools\)
IF EXIST "tools\run_services.py" (
    echo 🚀 Starting all services from tools\...
    %PYEXE% "tools\run_services.py"
) ELSE IF EXIST "run_services.py" (
    echo 🚀 Starting all services from root...
    %PYEXE% "run_services.py"
) ELSE (
    echo ❌ Could not find run_services.py in project root or tools\
    pause
    exit /b
)

echo.
echo ✅ All services launched! Press Ctrl+C to stop them.
pause
