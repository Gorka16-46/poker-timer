"""Pydantic-модели домена: уровни, игроки, настройки, снимок состояния."""

from __future__ import annotations

import time
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, computed_field


class LevelType(str, Enum):
    """Тип уровня: обычная игра или перерыв."""

    REGULAR = "regular"
    BREAK = "break"


class Level(BaseModel):
    """Строка турнирной структуры блайндов."""

    index: int = 0
    duration_min: int = Field(default=20, ge=1, le=180)
    sb: int = Field(default=0, ge=0)
    bb: int = Field(default=0, ge=0)
    ante: int = Field(default=0, ge=0)
    type: LevelType = LevelType.REGULAR
    # Название используется для перерывов: «Перерыв 10 мин» и т.п.
    name: str = ""

    @computed_field
    @property
    def is_break(self) -> bool:
        return self.type == LevelType.BREAK

    def display_name(self, number: int | None = None) -> str:
        if self.type == LevelType.BREAK:
            return self.name or f"Перерыв {self.duration_min} мин"
        n = self.index if number is None else number
        return f"Уровень {n}"


class Player(BaseModel):
    """Участник турнира."""

    id: int
    name: str
    seat: int | None = None
    stack: int = 0
    entries: int = 1  # обычные входы (в т.ч. late entry)
    rebuys: int = 0
    addons: int = 0
    eliminated: bool = False

    @computed_field
    @property
    def total_buyins(self) -> int:
        """Сколько «взносов» принёс игрок: входы + ребаи + аддоны."""
        return self.entries + self.rebuys + self.addons


class TournamentSettings(BaseModel):
    """Финансовые и общие настройки турнира."""

    name: str = "Домашний турнир"
    start_stack: int = Field(default=10000, ge=0)
    start_players: int = Field(default=9, ge=1)
    buyin: float = Field(default=1000.0, ge=0)
    org_percent: float = Field(default=0.0, ge=0, le=100)
    cash_deduction: float = Field(default=0.0, ge=0)
    # Через сколько уровней ставить автоматический перерыв
    break_every: int = Field(default=4, ge=0)
    # Размер ребая / аддона в фишках.
    # None — «как стартовый стек» (подтягивается из start_stack).
    rebuy_chips: int | None = Field(default=None, ge=0)
    addon_chips: int | None = Field(default=None, ge=0)


class TournamentInfo(BaseModel):
    """Метаданные турнира."""

    name: str = "Новый турнир"
    start_stack: int = 10000
    start_players: int = 9
    started_at: float | None = None  # unix-время старта турнира


class TimerState(BaseModel):
    """Состояние таймера уровней."""

    level_index: int = 0
    is_running: bool = False
    # Остаток уровня в миллисекундах, зафиксированный в момент паузы/перехода
    remaining_ms_at_pause: int = 20 * 60 * 1000
    # Момент (unix-время), с которого идёт отсчёт; None если на паузе
    running_since: float | None = None
    # Флаг, что текущий уровень уже «прозвенел» — чтобы звук не дублировался
    level_finished: bool = False


class TournamentSnapshot(BaseModel):
    """Снимок всего состояния, который пишется в БД и рассылается клиентам."""

    info: TournamentInfo = Field(default_factory=TournamentInfo)
    settings: TournamentSettings = Field(default_factory=TournamentSettings)
    levels: list[Level] = Field(default_factory=list)
    players: list[Player] = Field(default_factory=list)
    timer: TimerState = Field(default_factory=TimerState)
    # Актуальное «серверное время» — по нему клиент вычисляет смещение часов
    server_time: float = Field(default_factory=time.time)

    def find_player(self, player_id: int) -> Player | None:
        for p in self.players:
            if p.id == player_id:
                return p
        return None


class GeneratorRequest(BaseModel):
    """Параметры генератора структуры."""

    players: int = Field(default=20, ge=2, le=500)
    hours: float = Field(default=4, gt=0, le=24)
    start_stack: int = Field(default=20000, ge=100, le=10_000_000)
    level_minutes: int = Field(default=20, ge=1, le=120)


class LevelCreate(BaseModel):
    duration_min: int = 20
    sb: int = 0
    bb: int = 0
    ante: int = 0
    type: LevelType = LevelType.REGULAR
    name: str = ""


class ActionResponse(BaseModel):
    ok: bool = True
    detail: str = ""
    snapshot: dict[str, Any] | None = None
