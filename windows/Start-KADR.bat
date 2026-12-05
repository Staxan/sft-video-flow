@echo off
setlocal
chcp 65001 >nul
title КАДР - запуск
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-KADR.ps1"
if errorlevel 1 pause
