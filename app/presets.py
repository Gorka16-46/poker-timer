"""Готовые пресеты структур блайндов.

Анте — в формате Big Blind Ante: равно BB и платится с позиции BB,
начиная со 2-го уровня. На 1-м уровне анте нет.
"""

from __future__ import annotations

from .models import Level, LevelType


def _bba(bb: int) -> int:
    """Big Blind Ante: анте равно большому блайнду."""
    return bb


def _regular_levels(duration: int, blinds: list[tuple[int, int]]) -> list[Level]:
    levels: list[Level] = []
    for i, (sb, bb) in enumerate(blinds, start=1):
        ante = 0 if i == 1 else _bba(bb)
        levels.append(
            Level(
                index=len(levels) + 1,
                duration_min=duration,
                sb=sb,
                bb=bb,
                ante=ante,
                type=LevelType.REGULAR,
            )
        )
    return levels


def _insert_breaks(levels: list[Level], every: int, break_minutes: int = 10) -> list[Level]:
    """Вставить перерывы после каждых `every` игровых уровней."""
    if every <= 0:
        return levels
    result: list[Level] = []
    count = 0
    for lvl in levels:
        result.append(lvl)
        if lvl.type == LevelType.REGULAR:
            count += 1
            if count % every == 0:
                result.append(
                    Level(
                        index=len(result) + 1,
                        duration_min=break_minutes,
                        type=LevelType.BREAK,
                        name=f"Перерыв {break_minutes} мин",
                    )
                )
    # Перенумеровать
    for i, lvl in enumerate(result, start=1):
        lvl.index = i
    return result


# Блинд-структуры (без перерывов), анте выставится автоматически (BBA)
_TURBO_BLINDS = [
    (100, 100), (100, 200), (200, 300), (300, 400), (400, 600),
    (500, 1000), (800, 1500), (1000, 2000), (1500, 3000), (2000, 4000),
    (3000, 6000), (4000, 8000), (5000, 10000), (8000, 15000), (10000, 20000),
    (15000, 30000), (20000, 40000), (30000, 60000),
]

_NORMAL_BLINDS = [
    (100, 200), (100, 200), (200, 300), (200, 400), (300, 600),
    (400, 800), (500, 1000), (600, 1200), (800, 1600), (1000, 2000),
    (1500, 3000), (2000, 4000), (2500, 5000), (3000, 6000), (4000, 8000),
    (5000, 10000), (6000, 12000), (8000, 16000),
]

_DEEPSTACK_BLINDS = [
    (100, 100), (100, 200), (100, 200), (200, 300), (200, 400),
    (300, 600), (400, 800), (500, 1000), (600, 1200), (800, 1600),
    (1000, 2000), (1200, 2400), (1500, 3000), (2000, 4000), (2500, 5000),
    (3000, 6000), (4000, 8000), (5000, 10000),
]


def turbo_10() -> list[Level]:
    """«Турбо 10 мин»: уровни по 10 минут, перерыв каждые 6 уровней."""
    levels = _regular_levels(10, _TURBO_BLINDS)
    return _insert_breaks(levels, every=6, break_minutes=5)


def normal_20() -> list[Level]:
    """«Обычная 20 мин»: уровни по 20 минут, перерыв каждые 4 уровня."""
    levels = _regular_levels(20, _NORMAL_BLINDS)
    return _insert_breaks(levels, every=4, break_minutes=10)


def deepstack_30() -> list[Level]:
    """«Deepstack 30 мин»: уровни по 30 минут, перерыв каждые 3 уровня."""
    levels = _regular_levels(30, _DEEPSTACK_BLINDS)
    return _insert_breaks(levels, every=3, break_minutes=15)


PRESETS: dict[str, dict] = {
    "turbo": {
        "id": "turbo",
        "name": "Турбо 10 мин",
        "level_minutes": 10,
        "break_minutes": 5,
        "start_stack": 10000,
        "build": turbo_10,
    },
    "normal": {
        "id": "normal",
        "name": "Обычная 20 мин",
        "level_minutes": 20,
        "break_minutes": 10,
        "start_stack": 20000,
        "build": normal_20,
    },
    "deepstack": {
        "id": "deepstack",
        "name": "Deepstack 30 мин",
        "level_minutes": 30,
        "break_minutes": 15,
        "start_stack": 30000,
        "build": deepstack_30,
    },
}


def preset_list() -> list[dict]:
    """Метаданные пресетов для UI (без функций)."""
    return [
        {
            "id": p["id"],
            "name": p["name"],
            "level_minutes": p["level_minutes"],
            "break_minutes": p["break_minutes"],
            "start_stack": p["start_stack"],
        }
        for p in PRESETS.values()
    ]


def build_preset(preset_id: str) -> list[Level] | None:
    preset = PRESETS.get(preset_id)
    if preset is None:
        return None
    return preset["build"]()
