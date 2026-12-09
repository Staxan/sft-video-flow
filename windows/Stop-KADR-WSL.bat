@echo off
setlocal
chcp 65001 >nul
title КАДР - остановка в WSL
set "WslDistro=Ubuntu-24.04"
wsl.exe -d %WslDistro% -- bash -lc "systemctl --user stop kadr.service"
exit /b 0
