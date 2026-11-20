"""Точка входа FastAPI-приложения.

Запуск:
    uvicorn app.main:app --host 0.0.0.0 --port 8000
или через run.py (читает HOST/PORT из окружения).
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .config import HOST, PORT, STATIC_DIR  # noqa: F401 (HOST/PORT для документации)
from .manager import TournamentManager
from .routes import api, pages
from .storage import Storage
from .ws import router as ws_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
)
logger = logging.getLogger("poker")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Инициализация менеджера и тикера при старте, корректная остановка."""
    storage = Storage()
    manager = TournamentManager(storage)
    await manager.init()
    app.state.manager = manager
    await manager.start_ticker()
    logger.info("Poker Timer запущен, состояние в SQLite: %s", storage.path)
    try:
        yield
    finally:
        await manager.stop_ticker()
        logger.info("Poker Timer остановлен")


app = FastAPI(title="ROYAL POKER CLUB — Poker Timer", lifespan=lifespan)

# Статика (CSS/JS) — раздаётся локально, без CDN
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

app.include_router(pages.router)
app.include_router(api.router)
app.include_router(ws_router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}
