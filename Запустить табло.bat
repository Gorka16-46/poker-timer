@echo off
chcp 866 >nul
title ROYAL POKER CLUB - Poker Timer
cd /d "%~dp0"

echo ================================================
echo   ROYAL POKER CLUB - таймер турнира
echo ================================================
echo.
echo ВАЖНО: это окно нельзя закрывать во время турнира.
echo.

REM --- 1. Ищем Python: сначала рабочее окружение рядом, потом системный ---
set "PY=%~dp0.venv\Scripts\python.exe"
if exist "%PY%" goto check_deps

set "PY="
where py >nul 2>&1 && set "PY=py"
if not defined PY (
    where python >nul 2>&1 && set "PY=python"
)
if not defined PY goto no_python

REM --- 2. Первый запуск: создаём окружение и ставим зависимости ---
echo Первый запуск: подготавливаю программу (1-2 минуты)...
%PY% -m venv .venv
if errorlevel 1 goto venv_failed
set "PY=%~dp0.venv\Scripts\python.exe"

:check_deps
"%PY%" -c "import fastapi, uvicorn, aiosqlite" >nul 2>&1
if not errorlevel 1 goto run

echo Устанавливаю необходимые компоненты...
"%PY%" -m pip install --upgrade pip >nul 2>&1
"%PY%" -m pip install -r requirements.txt
if errorlevel 1 goto deps_failed

:run
echo.
echo Запускаю табло... Браузер откроется автоматически.
echo Чтобы остановить - закройте это окно или нажмите Ctrl+C.
echo.
"%PY%" run.py
goto end

:no_python
echo.
echo [ОШИБКА] Python не найден на этом компьютере.
echo Установите Python 3.10 или новее с https://www.python.org/downloads/
echo ВАЖНО: при установке поставьте галочку "Add Python to PATH".
echo.
pause
goto end

:venv_failed
echo.
echo [ОШИБКА] Не удалось создать рабочее окружение. Проверьте установку Python.
echo.
pause
goto end

:deps_failed
echo.
echo [ОШИБКА] Не удалось установить компоненты. Проверьте интернет и повторите.
echo.
pause
goto end

:end
pause