@echo off
setlocal
chcp 65001 >nul
title КАДР - запуск в WSL

set "WslDistro=Ubuntu-24.04"
set "Port=8766"
set "HealthUrl=http://127.0.0.1:%Port%/api/health"
set "AppUrl=http://127.0.0.1:%Port%/"

where wsl.exe >nul 2>nul
if errorlevel 1 (
  echo WSL не найден.
  pause
  exit /b 1
)

wsl.exe -d %WslDistro% -- bash -lc "systemctl --user start kadr.service" >nul 2>&1

for /L %%I in (1,1,30) do (
  curl.exe -fsS --max-time 2 "%HealthUrl%" >nul 2>nul
  if not errorlevel 1 goto :open
  timeout /t 1 /nobreak >nul
)

echo КАДР не ответил на порту %Port%.
echo Проверь WSL-сервис: wsl.exe -d %WslDistro% -- systemctl --user status kadr.service
pause
exit /b 1

:open
start "" "%AppUrl%"
exit /b 0
