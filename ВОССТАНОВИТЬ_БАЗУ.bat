@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONPATH=%~dp0vendor;%PYTHONPATH%"
python reset_db.py
if errorlevel 1 py -3 reset_db.py
pause