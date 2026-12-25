@echo off
chcp 65001 >nul
cd /d %~dp0
title tg-compare
set PYTHONUTF8=1
runtime\python.exe -X utf8 tg_compare.py
echo.
pause
