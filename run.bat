@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist logs mkdir logs
set PYTHONIOENCODING=utf-8
echo ===== %date% %time% ===== >> logs\run.log
".venv\Scripts\python.exe" main.py >> logs\run.log 2>&1
