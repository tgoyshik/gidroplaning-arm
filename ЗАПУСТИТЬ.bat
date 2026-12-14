@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONPATH=%~dp0vendor;%PYTHONPATH%"
title ARM VPP

python --version >nul 2>&1
if not errorlevel 1 goto run_python

py -3 --version >nul 2>&1
if not errorlevel 1 goto run_py

echo.
echo Python not found. Install Python 3.10 or newer from python.org.
echo During installation enable "Add Python to PATH".
echo.
pause
exit /b 1

:run_python
python -c "import openpyxl" >nul 2>&1
if errorlevel 1 (
    echo Installing openpyxl...
    python -m pip install openpyxl
)
python main.py
if errorlevel 1 pause
exit /b 0

:run_py
py -3 -c "import openpyxl" >nul 2>&1
if errorlevel 1 (
    echo Installing openpyxl...
    py -3 -m pip install openpyxl
)
py -3 main.py
if errorlevel 1 pause
exit /b 0