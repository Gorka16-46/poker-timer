"""Конфигурация приложения.

Все пути определяются относительно точки входа (корень проекта).
Никаких абсолютных путей не хардкодится — проект должен работать
и в локальной папке, и внутри Docker-контейнера.
"""

from __future__ import annotations

import os
from pathlib import Path

# Корень проекта: app/config.py -> app/ -> корень
BASE_DIR: Path = Path(__file__).resolve().parents[1]

APP_DIR: Path = BASE_DIR / "app"
TEMPLATES_DIR: Path = APP_DIR / "templates"
STATIC_DIR: Path = APP_DIR / "static"

# Каталог данных (SQLite) — рядом с кодом, внутри проекта
DATA_DIR: Path = Path(os.environ.get("POKER_DATA_DIR", BASE_DIR / "data")).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH: Path = DATA_DIR / "tournament.db"

# Сетевые настройки (порт и хост — из окружения, дефолт из ТЗ)
HOST: str = os.environ.get("HOST", "0.0.0.0")
PORT: int = int(os.environ.get("PORT", "8000"))

# Частота серверного тикера (секунды). Источник истины — сервер:
# клиенты только рисуют присланное значение.
TICK_INTERVAL: float = 0.25

# Порог предупреждения о конце уровня (секунды)
WARNING_SECONDS: int = 10
