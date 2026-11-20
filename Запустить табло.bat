@echo off
chcp 866 >nul
title ROYAL POKER CLUB - Poker Timer
cd /d "%~dp0"

echo ================================================
echo   ROYAL POKER CLUB - запуск табло
echo ================================================
echo.
echo ВАЖНО: не закрывайте это окно во время турнира.
echo Остановить сервер - Ctrl+C или закрыть окно.
echo.

REM --- 1. Ищем Python: сначала готовое окружение, потом системный ---
set "PY=%~dp0.venv\Scripts\python.exe"
if exist "%PY%" goto check_deps

set "PY="
where py >nul 2>&1 && set "PY=py"
if not defined PY (
    where python >nul 2>&1 && set "PY=python"
)
if not defined PY goto no_python

REM --- 2. Первый запуск: создаём окружение (1-2 минуты) ---
echo Первый запуск: готовим программу (1-2 минуты)...
%PY% -m venv .venv
if errorlevel 1 goto venv_failed
set "PY=%~dp0.venv\Scripts\python.exe"

:check_deps
REM Проверяем все зависимости сервера, а не только часть
"%PY%" -c "import fastapi, uvicorn, aiosqlite, jinja2" >nul 2>&1
if not errorlevel 1 goto run

echo Не хватает компонентов, устанавливаем...
"%PY%" -m pip install --upgrade pip >nul 2>&1
"%PY%" -m pip install -r requirements.txt
if errorlevel 1 goto deps_failed

:run
REM UTF-8 для вывода Python: в консоли CP866 кириллица иначе станет "??".
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
echo.
echo Запускаем... Браузер откроется автоматически.
echo Адрес панели: http://127.0.0.1:8000/admin
echo Не закрывайте это окно во время турнира.
echo.
"%PY%" run.py
if errorlevel 1 goto run_failed
goto end

:no_python
echo.
echo [ОШИБКА] Python не найден на этом компьютере.
echo Установите Python 3.10 или новее: https://www.python.org/downloads/
echo ВАЖНО: при установке поставьте галочку "Add Python to PATH".
echo.
pause
goto end

:venv_failed
echo.
echo [ОШИБКА] Не удалось создать рабочую папку программы.
echo Проверьте, что папка проекта доступна для записи.
echo.
pause
goto end

:deps_failed
echo.
echo [ОШИБКА] Не удалось поставить компоненты. Проверьте интернет.
echo Подробности обычно написаны выше.
echo.
pause
goto end

:run_failed
echo.
echo [ОШИБКА] Сервер не запустился. Частые причины:
echo   - порт 8000 уже занят другой программой;
echo   - проект лежит на сетевом диске или в защищённой папке.
echo Журнал ошибок: data\poker_timer.log
echo.
pause
goto end

:end
REM Оставляем окно, чтобы были видны ошибки
pause
