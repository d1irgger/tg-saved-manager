@echo off
chcp 65001 >nul
cd /d %~dp0
title Metadata Screen
set PYTHONUTF8=1
runtime\python.exe metadata_screen.py %*
echo.
pause
