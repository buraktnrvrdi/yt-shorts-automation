@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist logs mkdir logs
set PYTHONIOENCODING=utf-8
echo ===== LONG %date% %time% ===== >> logs\run.log
".venv\Scripts\python.exe" main.py --long >> logs\run.log 2>&1
