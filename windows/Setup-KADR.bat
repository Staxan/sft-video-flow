@echo off
setlocal
chcp 65001 >nul
title КАДР - подготовка окружения

cd /d "%~dp0.."
echo Каталог: %CD%

if not exist ".venv\Scripts\python.exe" (
  echo Создаю виртуальное окружение...
  py -3.12 -m venv .venv
  if errorlevel 1 py -3 -m venv .venv
  if errorlevel 1 goto :error
)

echo Устанавливаю зависимости...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto :error
".venv\Scripts\python.exe" -m pip install -e .
if errorlevel 1 goto :error

echo.
set "SFT_VIDEO_FLOW_HOME=%LOCALAPPDATA%\KADR"
echo Проверка установки...
".venv\Scripts\python.exe" -m sft_video_flow doctor
if errorlevel 1 goto :error
exit /b 0

:error
echo.
echo Не удалось подготовить окружение.
exit /b 1
