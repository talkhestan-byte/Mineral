@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Checking Python packages...
python -m pip install -r requirements-screen.txt
if errorlevel 1 (echo Package installation failed.& pause& exit /b 1)
set PYTHONPATH=%~dp0
python main.py
pause
