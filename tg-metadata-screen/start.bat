@echo off
chcp 65001 >nul
cd /d %~dp0
title TG Metadata Screen
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
if exist runtime\python.exe goto run
echo Runtime missing. Please extract the whole zip first, do not run start.bat alone.
pause
exit /b 1
:run
runtime\python.exe metadata_screen.py %*
echo.
echo Finished. Report: screen-report.html / screen.csv
pause
