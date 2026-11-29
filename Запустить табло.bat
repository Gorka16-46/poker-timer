@echo off
chcp 65001 >nul
title ROYAL POKER CLUB - Poker Timer
cd /d "%~dp0"

echo ================================================
echo   ROYAL POKER CLUB - табло турнира
echo ================================================
echo.
echo Внимание: не выключайте это окно во время турнира.
echo Остановить сервер - Ctrl+C или закрыть окно.
echo.

REM --- 1. Ищем Python: сначала локальный venv, потом системный ---
set "VENV=%~dp0.venv"
set "PY=%VENV%\Scripts\python.exe"

REM Старый venv мог переехать с другого компьютера или пользователя:
REM файл python.exe на месте, но указывает на несуществующий путь.
if exist "%PY%" (
    "%PY%" -c "import sys" >nul 2>&1
    if errorlevel 1 (
        echo [ВНИМАНИЕ] Найдено виртуальное окружение от другого компьютера.
        echo              Оно не работает здесь - пересоздаем...
        rmdir /s /q "%VENV%" >nul 2>&1
    )
)

if exist "%PY%" goto check_deps

set "PY="
where py >nul 2>&1 && set "PY=py"
if not defined PY (
    where python >nul 2>&1 && set "PY=python"
)
if not defined PY goto no_python

REM --- 2. Первый запуск: создаем окружение (1-2 минуты) ---
echo Первый запуск: готовим программу (1-2 минуты)...
%PY% -m venv .venv
if errorlevel 1 goto venv_failed
set "PY=%VENV%\Scripts\python.exe"

if not exist "%PY%" goto no_python

:check_deps
REM Проверяем не наличие файлов, а что модули реально импортируются
"%PY%" -c "import fastapi, uvicorn, aiosqlite, jinja2" >nul 2>&1
if not errorlevel 1 goto run

echo Не хватает компонентов, устанавливаем...
echo (подробный отчет пишется в install.log)
"%PY%" -m pip install --upgrade pip >nul 2>&1
"%PY%" -m pip install -r requirements.txt > "%~dp0install.log" 2>&1
if errorlevel 1 goto deps_failed

REM Двойная проверка: установка прошла без ошибок, но модули не видны
"%PY%" -c "import fastapi, uvicorn, aiosqlite, jinja2" >nul 2>&1
if errorlevel 1 goto deps_broken

:run
REM UTF-8 и для Python, и для консоли (chcp 65001 выше) - кириллица не ломается
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
echo.
echo Запускаем... браузер откроется автоматически.
echo Если не открылся: http://127.0.0.1:8000/admin
echo Внимание: не выключайте это окно во время турнира.
echo.
"%PY%" run.py
if errorlevel 1 goto run_failed
goto end

:no_python
echo.
echo [ОШИБКА] Python не найден на этом компьютере.
echo.
echo Что делать:
echo   1. Скачайте Python 3.11: https://www.python.org/downloads/
echo   2. При установке ОБЯЗАТЕЛЬНО отметьте галочку "Add Python to PATH".
echo   3. Перезапустите этот файл.
echo.
pause
goto end

:venv_failed
echo.
echo [ОШИБКА] Не удалось создать рабочую папку программы (.venv).
echo.
echo Возможные причины:
echo   - нет прав на запись в папку с программой
echo     (не запускайте из Program Files, скопируйте на флешку или в Документы);
echo   - антивирус блокирует создание файлов;
echo   - установлена слишком старая версия Python.
echo.
pause
goto end

:deps_failed
echo.
echo [ОШИБКА] Не удалось установить компоненты.
echo.
echo Обратите внимание: причина НЕ в интернете.
echo.
echo Что делать:
echo   1. Удалите папку ".venv" в этой папке;
echo   2. Запустите этот файл снова.
echo.
echo Если не помогло - откройте install.log (в этой же папке),
echo там написана точная причина ошибки.
echo.
if exist "%~dp0install.log" (
    echo --- последние строки install.log ---
    powershell -NoProfile -Command "Get-Content -LiteralPath '%~dp0install.log' -Tail 15"
    echo --------------------------------------
    echo.
)
pause
goto end

:deps_broken
echo.
echo [ОШИБКА] Компоненты скачались, но не загружаются.
echo.
echo Что делать:
echo   1. Удалите папку ".venv" в этой папке;
echo   2. Запустите этот файл снова.
echo.
echo Если не помогло - откройте install.log (в этой же папке).
echo.
pause
goto end

:run_failed
echo.
echo [ОШИБКА] Сервер не запустился. Причины бывают такие:
echo   - порт 8000 уже занят другой программой;
echo   - проект лежит в сетевой папке или в OneDrive.
echo Журнал ошибки: data\poker_timer.log
echo.
pause
goto end

:end
REM Пауза, чтобы окно не закрылось и текст ошибки можно было прочитать
pause
