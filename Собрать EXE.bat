@echo off
chcp 65001 >nul
title ROYAL POKER CLUB - сборка PokerTimer.exe
cd /d "%~dp0"

echo ================================================
echo   ROYAL POKER CLUB - сборка PokerTimer.exe
echo ================================================
echo.
echo Собираем один файл, который запускается без Python.
echo Это делается ОДИН РАЗ на компьютере разработчика.
echo.

REM --- 1. Отдельное окружение для сборки, чтобы не мусорить в рабочем ---
set "BPY=%~dp0.venv-build\Scripts\python.exe"
if not exist "%BPY%" (
    echo Готовим окружение сборки...
    set "PY="
    where py >nul 2>&1 && set "PY=py"
    if not defined PY (
        where python >nul 2>&1 && set "PY=python"
    )
    if not defined PY goto no_python
    %PY% -m venv .venv-build
    if errorlevel 1 goto venv_failed
)

REM --- 2. Ставим PyInstaller и рабочие зависимости ---
echo Ставим PyInstaller и зависимости...
"%BPY%" -m pip install --upgrade pip >nul 2>&1
"%BPY%" -m pip install -r requirements-build.txt > "%~dp0build.log" 2>&1
if errorlevel 1 goto build_deps_failed
"%BPY%" -m pip install -r requirements.txt >> "%~dp0build.log" 2>&1
if errorlevel 1 goto build_deps_failed

REM --- 3. Чистим прошлую сборку ---
if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"

REM --- 4. Собираем ---
echo Собираем .exe (2-5 минут, окно не закрывать)...
"%BPY%" -m PyInstaller poker_timer.spec --noconfirm --clean >> "%~dp0build.log" 2>&1
if errorlevel 1 goto build_failed

if not exist "dist\PokerTimer.exe" goto build_failed

echo.
echo ================================================
echo   ГОТОВО
echo ================================================
for %%F in (dist\PokerTimer.exe) do echo   Файл: %%~fF  (%%~zF байт)
echo.
echo   Скопируйте dist\PokerTimer.exe в любую папку
echo   (рабочий стол, флешка) и запускайте двойным щелчком.
echo   Рядом появится папка data - там база и лог.
echo ================================================
echo.
pause
goto end

:no_python
echo.
echo [ОШИБКА] Python не найден. Сборка возможна только на компьютере
echo           с установленным Python 3.11.
echo.
pause
goto end

:venv_failed
echo.
echo [ОШИБКА] Не удалось создать окружение сборки .venv-build.
echo           Возможен антивирус или нехватка прав.
echo.
pause
goto end

:build_deps_failed
echo.
echo [ОШИБКА] Не удалось установить зависимости сборки.
echo           Подробности: build.log
echo.
if exist "%~dp0build.log" (
    powershell -NoProfile -Command "Get-Content -LiteralPath '%~dp0build.log' -Tail 15"
)
pause
goto end

:build_failed
echo.
echo [ОШИБКА] Сборка не удалась.
echo           Подробности: build.log
echo.
if exist "%~dp0build.log" (
    powershell -NoProfile -Command "Get-Content -LiteralPath '%~dp0build.log' -Tail 25"
    echo --------------------------------------------
)
pause
goto end

:end
pause
