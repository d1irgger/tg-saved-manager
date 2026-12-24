@echo off
chcp 65001 >nul
cd /d %~dp0
title tdl-forward
set PYTHONUTF8=1
runtime\python.exe -X utf8 tdl_forward.py
echo.
pause
