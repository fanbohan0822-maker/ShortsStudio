@echo off
chcp 65001 >nul
cd /d "%~dp0"
for %%I in ("%CD%") do set "EP=%%~nxI"
python -X utf8 "..\build.py" "%EP%"
if not errorlevel 1 start "" "%CD%\renders"
pause
