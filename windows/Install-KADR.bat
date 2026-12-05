@echo off
setlocal
chcp 65001 >nul
title КАДР - установка

set "TARGET=%USERPROFILE%\Apps\KADR"
if not exist "%USERPROFILE%\Apps" mkdir "%USERPROFILE%\Apps"

where git >nul 2>nul
if errorlevel 1 (
  echo Git не найден. Установите Git for Windows и повторите.
  pause
  exit /b 1
)

where py >nul 2>nul
if errorlevel 1 (
  echo Python Launcher не найден. Установите Python 3.11 или 3.12.
  pause
  exit /b 1
)

if not exist "%TARGET%\.git" (
  echo Клонирую КАДР в "%TARGET%"...
  git clone https://github.com/Staxan/sft-video-flow "%TARGET%"
  if errorlevel 1 goto :error
) else (
  echo Обновляю существующую установку...
  git -C "%TARGET%" pull --ff-only
)

call "%TARGET%\windows\Setup-KADR.bat"
if errorlevel 1 goto :error

echo.
echo Установка завершена.
echo Запуск: "%TARGET%\windows\Start-KADR.bat"
echo Адрес:  http://localhost:8767
pause
exit /b 0

:error
echo.
echo Установка завершилась с ошибкой.
pause
exit /b 1
