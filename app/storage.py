"""Хранение состояния турнира в SQLite (папка data/ рядом с кодом).

Храним один актуальный снимок как JSON в таблице `state` (row id=1) плюс
короткую историю бэкапов. Такой подход прост и надёжен:
- запись атомарна (UPSERT),
- можно восстановиться после рестарта сервера,
- легко мигрировать на нормализованные таблицы при необходимости.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

import aiosqlite

from .config import DB_PATH
from .models import SavedPreset, TournamentSnapshot

logger = logging.getLogger("poker.storage")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    payload TEXT NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS backups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    payload TEXT NOT NULL,
    created_at REAL NOT NULL
);
-- Пользовательские пресеты структуры: сохраняются между сессиями
CREATE TABLE IF NOT EXISTS presets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    payload TEXT NOT NULL,
    created_at REAL NOT NULL
);
"""


class Storage:
    def __init__(self, path: str | None = None) -> None:
        self.path = str(path) if path else str(DB_PATH)

    async def init(self) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.executescript(_SCHEMA)
            await db.commit()

    async def load(self) -> TournamentSnapshot | None:
        """Загрузить последний сохранённый снимок (или None)."""
        async with aiosqlite.connect(self.path) as db:
            async with db.execute("SELECT payload FROM state WHERE id = 1") as cur:
                row = await cur.fetchone()
        if not row:
            return None
        try:
            data: dict[str, Any] = json.loads(row[0])
            return TournamentSnapshot.model_validate(data)
        except Exception as exc:  # noqa: BLE001 - повреждённый снимок не должен валить старт
            logger.warning("Не удалось прочитать сохранённое состояние: %s", exc)
            return None

    async def save(self, snapshot: TournamentSnapshot) -> None:
        payload = snapshot.model_dump_json()
        now = time.time()
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "INSERT INTO state (id, payload, updated_at) VALUES (1, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET payload=excluded.payload, "
                "updated_at=excluded.updated_at",
                (payload, now),
            )
            await db.commit()

    async def backup(self, snapshot: TournamentSnapshot) -> None:
        """Сохранить резервную копию (вызывается редко, чтобы не рос файл)."""
        payload = snapshot.model_dump_json()
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "INSERT INTO backups (payload, created_at) VALUES (?, ?)",
                (payload, time.time()),
            )
            # Держим не больше 20 последних бэкапов
            await db.execute(
                "DELETE FROM backups WHERE id NOT IN "
                "(SELECT id FROM backups ORDER BY id DESC LIMIT 20)"
            )
            await db.commit()

    # ------------------------------------------------------------------ #
    # Пользовательские пресеты структуры
    # ------------------------------------------------------------------ #
    async def list_presets(self) -> list[SavedPreset]:
        async with aiosqlite.connect(self.path) as db:
            async with db.execute(
                "SELECT id, name, payload, created_at FROM presets ORDER BY id"
            ) as cur:
                rows = await cur.fetchall()
        result: list[SavedPreset] = []
        for pid, name, payload, created_at in rows:
            try:
                parsed = json.loads(payload) if isinstance(payload, str) else payload
                result.append(
                    SavedPreset(
                        id=pid,
                        name=name,
                        levels=parsed,
                        created_at=created_at,
                    )
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("Пропущен повреждённый пресет %s: %s", name, exc)
        return result

    async def save_preset(self, preset: SavedPreset) -> SavedPreset:
        levels_json = json.dumps([lvl.model_dump() for lvl in preset.levels])
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                "INSERT INTO presets (name, payload, created_at) VALUES (?, ?, ?)",
                (preset.name, levels_json, preset.created_at),
            )
            await db.commit()
            new_id = cur.lastrowid
        return preset.model_copy(update={"id": new_id})

    async def delete_preset(self, preset_id: int) -> bool:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute("DELETE FROM presets WHERE id = ?", (preset_id,))
            await db.commit()
            return cur.rowcount > 0
