@echo off
setlocal
chcp 65001 >nul
title КАДР - остановка
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Stop-KADR.ps1"
if errorlevel 1 pause
