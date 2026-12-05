@echo off
setlocal
chcp 65001 >nul
title КАДР - остановка
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ^
  "$c = Get-NetTCPConnection -LocalPort 8767 -State Listen -ErrorAction SilentlyContinue; if (-not $c) { Write-Host 'КАДР не запущен.'; exit 0 }; $p = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue; if ($p -and $p.Path -like '*\KADR\.venv\Scripts\python.exe') { Stop-Process -Id $p.Id -Force; Write-Host 'КАДР остановлен.' } else { Write-Host 'Порт 8767 занят другим процессом. Остановка отменена.'; exit 1 }"
if errorlevel 1 pause
