@echo off
setlocal
chcp 65001 >nul
title КАДР - запуск в WSL
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-KADR-WSL.ps1"
if errorlevel 1 pause
