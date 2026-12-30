@echo off
cd /d "%~dp0"
python -X utf8 studio.py --open
if errorlevel 1 pause
