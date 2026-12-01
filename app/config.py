"""Конфигурация приложения.

Все пути определяются относительно точки входа (корень проекта).
Никаких абсолютных путей не хардкодится — проект должен работать
и в локальной папке, и внутри Docker-контейнера, и как .exe (PyInstaller).

Два разных корня — это важно:
  * RESOURCE_DIR — откуда читать шаблоны и статику. В .exe это временная
    папка распаковки (sys._MEIPASS), которую PyInstaller удаляет при выходе.
  * APP_HOME — куда писать данные. В .exe это папка рядом с самим .exe,
    чтобы база и логи не исчезали при перезапуске.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# .exe, собранный PyInstaller, выставляет sys.frozen
FROZEN: bool = bool(getattr(sys, "frozen", False))

if FROZEN:
    # Ресурсы лежат внутри однофайловой сборки
    RESOURCE_DIR: Path = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    # Данные — рядом с .exe: папка может быть на флешке или рабочем столе
    APP_HOME: Path = Path(sys.executable).resolve().parent
else:
    # Корень проекта: app/config.py -> app/ -> корень
    RESOURCE_DIR = APP_HOME = Path(__file__).resolve().parents[1]

APP_DIR: Path = RESOURCE_DIR / "app"
TEMPLATES_DIR: Path = APP_DIR / "templates"
STATIC_DIR: Path = APP_DIR / "static"

# Каталог данных (SQLite) — рядом с .exe (или внутри проекта при запуске из кода).
# В Docker POKER_DATA_DIR задаётся явно.
DATA_DIR: Path = Path(os.environ.get("POKER_DATA_DIR", APP_HOME / "data")).resolve()

# mkdir может не сработать (папка только для чтения): приложение должно
# сообщить об этом понятно, а не упасть с трейсбеком при импорте модуля.
try:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
except OSError as exc:  # pragma: no cover - зависит от прав ОС
    sys.stderr.write(
        f"[ОШИБКА] Не удалось создать папку данных: {DATA_DIR}\n"
        f"          {exc}\n"
        "          Скопируйте программу в папку, куда есть доступ на запись\n"
        "          (рабочий стол, Документы или флешку).\n"
    )
    raise SystemExit(1) from exc

DB_PATH: Path = DATA_DIR / "tournament.db"
LOG_PATH: Path = DATA_DIR / "poker_timer.log"

# Сетевые настройки (порт и хост — из окружения, дефолт из ТЗ)
HOST: str = os.environ.get("HOST", "0.0.0.0")
PORT: int = int(os.environ.get("PORT", "8000"))

# Частота серверного тикера (секунды). Источник истины — сервер:
# клиенты только рисуют присланное значение.
TICK_INTERVAL: float = 0.25

# Порог предупреждения о конце уровня (секунды)
WARNING_SECONDS: int = 10
