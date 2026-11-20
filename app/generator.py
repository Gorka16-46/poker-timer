"""Генератор турнирной структуры блайндов.

Вход: число игроков, желаемые часы, стартовый стек, длина уровня.
Выход: таблица уровней, где блайнды растут примерно ×1.3–1.5 за шаг, а к
финалу средний стек попадает в диапазон 10–20 больших блайндов.

Логика:
1. Считаем стартовый BB и финальный BB.
   - Общий чиповый пул = players * start_stack.
   - К финалу средний стек ~ средний стек на финальном столе (9 игроков),
     должен составить 10–20 BB. Берём цель ≈ 15 BB.
   - Финальный BB ≈ средний финальный стек / 15.
2. Число шагов роста N из длительности: N = ceil(hours*60 / level_minutes).
3. Коэффициент роста r = (final_bb / start_bb) ** (1 / (N-1)), затем
   проверяем, что r попадает в 1.3–1.5; если нет — корректируем start_bb.
4. Строим деньги «красивыми» числами, анте = BB (BBA) со 2-го уровня.
"""

from __future__ import annotations

import math

from .models import Level, LevelType

FINAL_TABLE_PLAYERS = 9
TARGET_FINAL_BB = 15.0  # средний стек финального стола в BB (в диапазоне 10–20)


def _round_sb(bb: float) -> int:
    """Малый блайнд — половина BB, округлённая вниз до «красивого» значения."""
    val = max(1, int(round(bb / 2)))
    return _pretty(val)


def _pretty(value: float) -> int:
    """Округлить число до «красивых» покерных значений."""
    v = max(1, float(value))
    if v <= 100:
        return max(1, int(round(v / 5.0)) * 5)
    for base in (100, 1000, 10000, 100000):
        step = base // 10 if base >= 1000 else base // 4
        if v < base * 10:
            return int(round(v / step) * step)
    # для очень больших — округляем до целых тысяч
    return int(round(v / 1000.0) * 1000)


def generate_structure(
    players: int, hours: float, start_stack: int, level_minutes: int
) -> list[Level]:
    """Сгенерировать структуру уровней под заданные параметры."""
    players = max(2, players)
    hours = max(0.25, hours)
    level_minutes = max(1, level_minutes)
    start_stack = max(100, start_stack)

    total_chips = players * start_stack
    # Средний стек финального стола
    final_table_stack = total_chips / min(players, FINAL_TABLE_PLAYERS)
    target_final_bb = max(50.0, final_table_stack / TARGET_FINAL_BB)

    n_levels = max(2, int(math.ceil(hours * 60 / level_minutes)))
    steps = n_levels - 1

    # Стартовый BB: 1/100 суммарного стека на игрока (стандарт ~100BB на старте)
    start_bb = max(10.0, start_stack / 100.0)
    # Подгоняем стартовый BB, чтобы итоговый коэффициент роста был в 1.3–1.5
    if steps > 0 and target_final_bb > start_bb:
        ideal_r = 1.4
        start_bb = target_final_bb / (ideal_r ** steps)
        start_bb = max(5.0, min(start_bb, start_stack / 50.0))
    # Итоговый коэффициент для фактических чисел
    r = (target_final_bb / start_bb) ** (1 / steps) if steps > 0 else 1.0
    # Ограничим его разумными рамками; деньги округляются в _pretty
    r = max(1.3, min(1.5, r))

    levels: list[Level] = []
    bb = max(1.0, _pretty(start_bb))
    for i in range(n_levels):
        sb = _round_sb(bb)
        bb_int = max(sb + 1, int(round(bb)))
        # Анте = BB со 2-го уровня (Big Blind Ante)
        ante = 0 if i == 0 else bb_int
        levels.append(
            Level(
                index=i + 1,
                duration_min=level_minutes,
                sb=sb,
                bb=bb_int,
                ante=ante,
                type=LevelType.REGULAR,
            )
        )
        bb = _pretty(bb * r)
        # Гарантируем строгий рост
        if bb <= bb_int:
            bb = _pretty(bb_int + max(1, bb_int * 0.05))

    # Перерывы: каждые 4 уровня (если структура достаточно длинная)
    if n_levels >= 8:
        levels = _insert_breaks(levels, every=4, break_minutes=10)
    return levels


def _insert_breaks(levels: list[Level], every: int, break_minutes: int = 10) -> list[Level]:
    result: list[Level] = []
    count = 0
    for lvl in levels:
        result.append(lvl)
        count += 1
        if count % every == 0:
            result.append(
                Level(
                    index=0,
                    duration_min=break_minutes,
                    type=LevelType.BREAK,
                    name=f"Перерыв {break_minutes} мин",
                )
            )
    for i, lvl in enumerate(result, start=1):
        lvl.index = i
    return result


def analyse_structure(
    levels: list[Level], players: int, start_stack: int
) -> dict:
    """Диагностика сгенерированной структуры (для тестов и превью в UI)."""
    regular = [l for l in levels if l.type == LevelType.REGULAR]
    if len(regular) < 2:
        return {"growth": [], "avg_growth": 1.0, "final_bb": 0, "final_stack_bb": 0.0}
    growth = [
        round(regular[i].bb / regular[i - 1].bb, 3)
        for i in range(1, len(regular))
        if regular[i - 1].bb
    ]
    final_bb = regular[-1].bb
    final_table_stack = players * start_stack / min(players, FINAL_TABLE_PLAYERS)
    return {
        "growth": growth,
        "avg_growth": round(sum(growth) / len(growth), 3) if growth else 1.0,
        "final_bb": final_bb,
        "final_stack_bb": round(final_table_stack / final_bb, 1) if final_bb else 0.0,
    }
