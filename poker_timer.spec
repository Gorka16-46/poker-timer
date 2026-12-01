# -*- mode: python ; coding: utf-8 -*-
"""Сборка Poker Timer в один .exe (PyInstaller).

Запуск (из корня проекта, в собранном окружении):
    .venv-build\\Scripts\\pyinstaller.exe poker_timer.spec --noconfirm

Результат: dist\\PokerTimer.exe — самодостаточный файл.
Рядом с ним при запуске создаётся папка data\\ (база и лог).
"""

from pathlib import Path

# Корень проекта — от него строим пути к ресурсам
PROJECT_ROOT = Path(SPECPATH).resolve()  # noqa: F821 - спец. переменная PyInstaller
APP_DIR = PROJECT_ROOT / "app"

# Шаблоны и статика будут распакованы в sys._MEIPASS/app/{templates,static}
datas = [
    (str(APP_DIR / "templates"), "app/templates"),
    (str(APP_DIR / "static"), "app/static"),
]

# uvicorn и его транспорт подключаются динамически через строки импорта —
# PyInstaller их не видит и без hiddenimports .exe падает на старте
hiddenimports = [
    "uvicorn",
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.loops.asyncio",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.protocols.websockets.websockets_impl",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "websockets",
    "websockets.legacy",
    "websockets.legacy.server",
    "aiosqlite",
    "jinja2",
    "jinja2.ext",
    "app",
    "app.main",
    "app.manager",
    "app.engine",
    "app.models",
    "app.storage",
    "app.presets",
    "app.config",
    "app.routes",
    "app.routes.api",
    "app.routes.pages",
    "app.ws",
]

a = Analysis(  # noqa: F821 - предоставляется PyInstaller
    ["run.py"],
    pathex=[str(PROJECT_ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # Тестовое и сборочное в exe не тащим — оно не нужно в турнире
    excludes=["pytest", "pytest_asyncio", "httpx", "PyInstaller", "tkinter"],
    noarchive=False,
)

pyz = PYZ(a.pure)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="PokerTimer",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,          # UPX ломает нативные .pyd и провоцирует ложные срабатывания антивирусов
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,       # окно с адресами для компьютера и телефона нужно пользователю
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
