@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (
    set "PY_CMD=py -3"
) else (
    where python >nul 2>nul
    if %errorlevel%==0 (
        set "PY_CMD=python"
    ) else (
        echo Python is not installed or not on PATH.
        echo Install Python 3.12 from python.org, then run this file again.
        pause
        exit /b 1
    )
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating local app environment...
    %PY_CMD% -m venv .venv
    if errorlevel 1 (
        echo Could not create the local app environment.
        pause
        exit /b 1
    )
)

echo Installing/updating app dependencies...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo Dependency install failed.
    pause
    exit /b 1
)

echo Starting Tactical Compass...
start "" ".venv\Scripts\pythonw.exe" "%~dp0tactical_compass.py"
endlocal
