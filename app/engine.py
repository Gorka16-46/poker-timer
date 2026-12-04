"""Чистая доменная логика турнира: таймер, стеки, призовой фонд.


Здесь нет никакого I/O и asyncio — только функции, которые легко тестировать.
Менеджер (`manager.py`) оборачивает эти функции мьютексом и сохраняет результат.

Главный принцип таймера: в состоянии хранится «остаток, зафиксированный при
паузе» + «момент старта отсчёта» (unix-время). Текущий остаток вычисляется
как разница — поэтому клиенты всегда видят одно и то же и нет накопления
ошибки при тиках.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from .models import Level, LevelType, Player, TimerState, TournamentSnapshot

MS_IN_MIN = 60_000


# --------------------------------------------------------------------------- #
# Таймер
# --------------------------------------------------------------------------- #
def remaining_ms(timer: TimerState, now: float | None = None) -> int:
    """Сколько миллисекунд осталось до конца текущего уровня."""
    now = time.time() if now is None else now
    if timer.is_running and timer.running_since is not None:
        elapsed = (now - timer.running_since) * 1000.0
        return max(0, int(timer.remaining_ms_at_pause - elapsed))
    return max(0, int(timer.remaining_ms_at_pause))


def current_level(snapshot: TournamentSnapshot) -> Level | None:
    if not snapshot.levels:
        return None
    idx = min(snapshot.timer.level_index, len(snapshot.levels) - 1)
    return snapshot.levels[idx]


def current_level_number(snapshot: TournamentSnapshot) -> int:
    """Сквозной номер уровня, не считая перерывов (для отображения)."""
    count = 0
    for i, lvl in enumerate(snapshot.levels):
        if lvl.type == LevelType.REGULAR:
            count += 1
        if i == snapshot.timer.level_index:
            return count
    return count


def level_duration_ms(snapshot: TournamentSnapshot, index: int) -> int:
    if not snapshot.levels:
        return 0
    if index < 0 or index >= len(snapshot.levels):
        index = max(0, min(index, len(snapshot.levels) - 1))
    return snapshot.levels[index].duration_min * MS_IN_MIN


def start_timer(snapshot: TournamentSnapshot, now: float | None = None) -> None:
    """Старт/возобновление отсчёта."""
    now = time.time() if now is None else now
    if snapshot.timer.is_running:
        return
    snapshot.timer.is_running = True
    snapshot.timer.running_since = now
    if snapshot.info.started_at is None:
        snapshot.info.started_at = now


def pause_timer(snapshot: TournamentSnapshot, now: float | None = None) -> None:
    """Пауза: фиксируем остаток, чтобы потом продолжить с того же места."""
    now = time.time() if now is None else now
    if not snapshot.timer.is_running:
        return
    snapshot.timer.remaining_ms_at_pause = remaining_ms(snapshot.timer, now)
    snapshot.timer.is_running = False
    snapshot.timer.running_since = None


def stop_timer(snapshot: TournamentSnapshot) -> None:
    """Стоп: таймер останавливается и текущий уровень сбрасывается в начале."""
    snapshot.timer.is_running = False
    snapshot.timer.running_since = None
    snapshot.timer.remaining_ms_at_pause = level_duration_ms(
        snapshot, snapshot.timer.level_index
    )
    snapshot.timer.level_finished = False


def goto_level(
    snapshot: TournamentSnapshot,
    index: int,
    now: float | None = None,
    carry_ms: int = 0,
) -> None:
    """Ручной переход на уровень по индексу (с сохранением статуса running).

    `carry_ms` — сколько миллисекунд уже «перебрано» сверх начала уровня.
    Используется тикером при проматывании нескольких уровней, чтобы время
    не сбрасывалось и клиенты видели корректный остаток.
    """
    now = time.time() if now is None else now
    if not snapshot.levels:
        return
    index = max(0, min(index, len(snapshot.levels) - 1))
    snapshot.timer.level_index = index
    snapshot.timer.remaining_ms_at_pause = max(
        0, level_duration_ms(snapshot, index) - carry_ms
    )
    snapshot.timer.level_finished = False
    if snapshot.timer.is_running:
        snapshot.timer.running_since = now


def next_level(
    snapshot: TournamentSnapshot, now: float | None = None, carry_ms: int = 0
) -> bool:
    """Переход на следующий уровень. Возвращает False, если турнир закончился."""
    if snapshot.timer.level_index + 1 >= len(snapshot.levels):
        # Последний уровень закончился — останавливаем таймер на нуле
        snapshot.timer.is_running = False
        snapshot.timer.running_since = None
        snapshot.timer.remaining_ms_at_pause = 0
        snapshot.timer.level_finished = True
        return False
    goto_level(snapshot, snapshot.timer.level_index + 1, now, carry_ms=carry_ms)
    return True


def prev_level(snapshot: TournamentSnapshot, now: float | None = None) -> bool:
    if snapshot.timer.level_index <= 0:
        goto_level(snapshot, 0, now)
        return False
    goto_level(snapshot, snapshot.timer.level_index - 1, now)
    return True


def adjust_time(snapshot: TournamentSnapshot, delta_min: int, now: float | None = None) -> None:
    """«+1 минута» / «−1 минута»: правим остаток с клампом в [0, duration].

    Если таймер запущен — пересчитываем базу, чтобы не сломать отсчёт.
    """
    now = time.time() if now is None else now
    duration_ms = level_duration_ms(snapshot, snapshot.timer.level_index)
    new_remaining = remaining_ms(snapshot.timer, now) + delta_min * MS_IN_MIN
    new_remaining = max(0, min(new_remaining, duration_ms))
    snapshot.timer.remaining_ms_at_pause = new_remaining
    if snapshot.timer.is_running:
        snapshot.timer.running_since = now


def tick(snapshot: TournamentSnapshot, now: float | None = None) -> bool:
    """Продвинуть таймер на текущий момент.

    Возвращает True, если произошла смена уровня (для запуска звука у клиентов).
    Переход может «проматывать» несколько уровней, если сервер долго стоял.

    Логика: пока текущий уровень просрочен, переходим на следующий, выставляя
    ему остаток = длительность минус «перебор» (сколько времени ушло сверх
    конца предыдущего уровня). Благодаря этому за один вызов проматывается
    столько уровней, сколько реально прошло.
    """
    now = time.time() if now is None else now
    if not snapshot.timer.is_running:
        return False
    if not snapshot.levels:
        return False

    changed = False
    guard = 0
    while True:
        guard += 1
        if guard > 10_000:  # защита от бесконечного цикла при странных данных
            break

        # Сколько миллисекунд прошло с начала отсчёта текущего уровня
        elapsed = 0
        if snapshot.timer.running_since is not None:
            elapsed = int((now - snapshot.timer.running_since) * 1000.0)

        remaining = snapshot.timer.remaining_ms_at_pause - elapsed
        if remaining > 0:
            break  # уровень ещё идёт

        # Текущий уровень закончился. Перебор — это сколько ушло сверх его конца.
        carry = -remaining

        if snapshot.timer.level_index + 1 >= len(snapshot.levels):
            # Турнир закончился: останавливаем таймер на нуле
            snapshot.timer.is_running = False
            snapshot.timer.running_since = None
            snapshot.timer.remaining_ms_at_pause = 0
            snapshot.timer.level_finished = True
            changed = True
            break

        # Переходим на следующий уровень с учётом перебора
        new_index = snapshot.timer.level_index + 1
        new_duration = level_duration_ms(snapshot, new_index)
        snapshot.timer.level_index = new_index
        snapshot.timer.remaining_ms_at_pause = max(0, new_duration - carry)
        snapshot.timer.running_since = now  # отсчёт новой базы с этого момента
        snapshot.timer.level_finished = False
        changed = True

    return changed


def warning_active(snapshot: TournamentSnapshot, now: float | None = None, threshold: int = 10) -> bool:
    """Идёт ли последние `threshold` секунд уровня (для мигания)."""
    if not snapshot.timer.is_running:
        return False
    rem = remaining_ms(snapshot.timer, now)
    return 0 < rem <= threshold * 1000


# --------------------------------------------------------------------------- #
# Игроки и финансы
# --------------------------------------------------------------------------- #
def active_players(snapshot: TournamentSnapshot) -> list[Player]:
    return [p for p in snapshot.players if not p.eliminated]


def chips_in_play(snapshot: TournamentSnapshot) -> int:
    """Суммарный стек активных игроков (выбывшие не считаются)."""
    return sum(p.stack for p in active_players(snapshot))


def average_stack(snapshot: TournamentSnapshot) -> float:
    """Средний стек = все фишки в игре / число оставшихся игроков.

    Делим на ОСТАВШИХСЯ: при вылете игрока фишки остаются на столе, но
    делятся на меньшее число людей — поэтому средний стек растёт, как и в
    реальном турнире. Если за столом уже никого (все выбыли), возвращаем 0.
    """
    count = players_left(snapshot)
    if not count:
        return 0.0
    return chips_in_game(snapshot) / count


@dataclass
class Financials:
    total_buyins: int
    gross_pool: float
    prize_pool: float
    paid_places: int


def total_rebuys(snapshot: TournamentSnapshot) -> int:
    """Всего ребаев в турнире: ручной счётчик + ребаи из поимённого списка."""
    manual = int(snapshot.rebuys or 0)
    from_players = sum(p.rebuys for p in snapshot.players)
    return manual + from_players


def total_addons(snapshot: TournamentSnapshot) -> int:
    """Всего аддонов в турнире: ручной счётчик + аддоны из поимённого списка."""
    manual = int(snapshot.addons or 0)
    from_players = sum(p.addons for p in snapshot.players)
    return manual + from_players


def players_count(snapshot: TournamentSnapshot) -> int:
    """Сколько игроков за столами (осталось в игре).

    Источник истины — счётчик `settings.players_left` из панели.
    Поимённый список, если он остался в сохранённых данных, на это число
    НЕ влияет: иначе счётчик «залипал» бы и кнопки не работали.
    """
    return players_left(snapshot)


def players_start(snapshot: TournamentSnapshot) -> int:
    """Сколько игроков было за столом изначально.

    Это база для «фишек в игре» и призового фонда: именно столько выдано
    стартовых стеков и столько взносов собрано.
    """
    return max(0, int(snapshot.settings.players_start or 0))


def players_left(snapshot: TournamentSnapshot) -> int:
    """Сколько игроков осталось в игре. Не может быть больше изначального."""
    left = max(0, int(snapshot.settings.players_left or 0))
    return min(left, players_start(snapshot))


def players_eliminated(snapshot: TournamentSnapshot) -> int:
    """Сколько игроков выбыло."""
    return max(0, players_start(snapshot) - players_left(snapshot))


def chips_in_game(snapshot: TournamentSnapshot) -> int:
    """Общее количество фишек в игре (формула А — по выдачам).

    ``изначальное число игроков × стартовый стек + ребаи × размер ребая
    + аддоны × размер аддона``

    Считается по ИЗНАЧАЛЬНОМУ числу игроков, а не по оставшемуся: при
    вылете игрока фишки не исчезают со стола, а переходят к победителю
    раздачи. Поэтому «фишки в игре» — величина постоянная, пока не
    добавляют ребаи и аддоны.

    Анте в формулу не входит: она перекладывается из стека в пот и не создаёт
    новых фишек.
    """
    players = players_start(snapshot)
    entries = players * snapshot.settings.start_stack
    rebuys = int(snapshot.rebuys or 0) * rebuy_chips(snapshot)
    addons = int(snapshot.addons or 0) * addon_chips(snapshot)
    return entries + rebuys + addons


def financials(snapshot: TournamentSnapshot) -> Financials:
    """Денежная сводка: сколько взносов собрано и какой из них призовой фонд.

    Взносы считаются по ИЗНАЧАЛЬНОМУ числу игроков: вылет не возвращает
    взнос и не уменьшает фонд. Поимённый список, если он остался от старых
    версий, в расчёт не берётся.
    """
    s = snapshot.settings
    players = players_start(snapshot)
    # Без поимённого списка: игроки + ребаи (каждый — один взнос)
    total_buyins = players + int(snapshot.rebuys or 0)
    active = players
    gross = s.buyin * total_buyins
    paid = max(1, active // 5 + 1)
    return Financials(
        total_buyins=total_buyins,
        gross_pool=gross,
        prize_pool=gross,
        paid_places=paid,
    )


def format_duration_ms(ms: int) -> str:
    """«12 ч 34 мин» / «1 ч 05 мин» / «34 мин». Для больших интервалов.

    Секунды намеренно не показываем: время до перерыва может быть 5-6 часов
    вперёд, и «04:12:37» мельтешило бы цифрами каждую секунду.
    """
    total_min = max(0, int(ms) // MS_IN_MIN)
    hours, minutes = divmod(total_min, 60)
    if hours <= 0:
        return f"{minutes} мин"
    return f"{hours} ч {minutes:02d} мин"


def next_break_info(
    snapshot: TournamentSnapshot, now: float | None = None
) -> dict[str, object] | None:
    """Когда следующий перерыв: имя, через сколько уровней и сколько времени.

    `ms_until` — остаток текущего уровня плюс длительности всех уровней до
    перерыва (сам перерыв не входит). Клиент считает время сам, локально
    интерполируя его между тиками, поэтому перерыв «тикает» каждую секунду.

    `time_until` — готовый текст вроде «1 ч 05 мин»; клиент использует его,
    только если серверный расчёт недоступен.
    """
    now = time.time() if now is None else now
    if not snapshot.levels:
        return None
    total_ms = remaining_ms(snapshot.timer, now)
    for i in range(snapshot.timer.level_index + 1, len(snapshot.levels)):
        lvl = snapshot.levels[i]
        if lvl.type == LevelType.BREAK:
            # Сколько уровней пройдёт до перерыва (сам перерыв не считаем)
            levels_before = sum(
                1
                for j in range(snapshot.timer.level_index + 1, i)
                if snapshot.levels[j].type == LevelType.REGULAR
            )
            # Время до перерыва: остаток текущего + длительности пропущенных
            ms_until = total_ms + sum(
                snapshot.levels[j].duration_min * MS_IN_MIN
                for j in range(snapshot.timer.level_index + 1, i)
            )
            return {
                "name": lvl.display_name(),
                "levels_away": levels_before + 1,
                "ms_until": ms_until,
                "time_until": format_duration_ms(ms_until),
            }
    return None


# --------------------------------------------------------------------------- #
# Игроки: действия
# --------------------------------------------------------------------------- #
def add_player(snapshot: TournamentSnapshot, name: str, seat: int | None = None) -> Player:
    new_id = max((p.id for p in snapshot.players), default=0) + 1
    player = Player(
        id=new_id,
        name=name.strip() or f"Игрок {new_id}",
        seat=seat,
        stack=snapshot.settings.start_stack,
        entries=1,
    )
    snapshot.players.append(player)
    return player


def rebuy_chips(snapshot: TournamentSnapshot) -> int:
    """Размер ребая в фишках (если не задан — стартовый стек)."""
    value = snapshot.settings.rebuy_chips
    return snapshot.settings.start_stack if value is None else value


def addon_chips(snapshot: TournamentSnapshot) -> int:
    """Размер аддона в фишках (если не задан — стартовый стек)."""
    value = snapshot.settings.addon_chips
    return snapshot.settings.start_stack if value is None else value


def rebuy(snapshot: TournamentSnapshot, player_id: int) -> Player | None:
    """Ребай: докупка стартового стека после проигрыша всех фишек.

    Допускается только при нулевом стеке (или после вылета). Ребай НЕ
    прибавляется к остатку, а выставляет стек равным размеру ребая —
    иначе игрок «докладывал» бы фишки, не проиграв свои.

    Raises:
        ValueError: если у игрока есть фишки (тогда нужен аддон).
    """
    p = snapshot.find_player(player_id)
    if p is None:
        return None
    if p.stack > 0 and not p.eliminated:
        raise ValueError("Ребай возможен только при нулевом стеке — используйте аддон")
    p.rebuys += 1
    p.stack = rebuy_chips(snapshot)
    p.eliminated = p.stack == 0
    return p


def addon(snapshot: TournamentSnapshot, player_id: int) -> Player | None:
    """Аддон: докупка фишек при наличии своих — прибавляется к стеку.

    Raises:
        ValueError: если игрок выбыл (сначала нужен ребай).
    """
    p = snapshot.find_player(player_id)
    if p is None:
        return None
    if p.eliminated or p.stack <= 0:
        raise ValueError("Аддон доступен только игроку с фишками — сначала ребай")
    p.addons += 1
    p.stack += addon_chips(snapshot)
    return p


def eliminate(snapshot: TournamentSnapshot, player_id: int) -> Player | None:
    p = snapshot.find_player(player_id)
    if p is None:
        return None
    p.stack = 0
    p.eliminated = True
    return p


# --------------------------------------------------------------------------- #
# Публичный снапшот состояния (то, что уходит клиентам)
# --------------------------------------------------------------------------- #
def build_state(snapshot: TournamentSnapshot, now: float | None = None) -> dict:
    """Собрать сериализуемое состояние с вычисленными полями.

    Клиенты получают уже готовые числа (остаток, средний стек и т.д.),
    чтобы фронтенд был максимально «тупым» и не расходился в расчётах.
    """
    now = time.time() if now is None else now
    snapshot.server_time = now
    lvl = current_level(snapshot)
    fin = financials(snapshot)
    rem = remaining_ms(snapshot.timer, now)
    brk = next_break_info(snapshot, now)
    return {
        "info": snapshot.info.model_dump(),
        "settings": snapshot.settings.model_dump(),
        "levels": [lvl.model_dump() for lvl in snapshot.levels],
        "players": [p.model_dump() for p in snapshot.players],
        "chips": {
            "start_stack": snapshot.settings.start_stack,
            "rebuy": rebuy_chips(snapshot),
            "addon": addon_chips(snapshot),
        },
        "timer": {
            **snapshot.timer.model_dump(),
            "remaining_ms": rem,
            "remaining_s": rem // 1000,
            "warning": warning_active(snapshot, now),
            "duration_ms": level_duration_ms(snapshot, snapshot.timer.level_index),
        },
        "current": {
            "index": snapshot.timer.level_index,
            "number": current_level_number(snapshot),
            "level": lvl.model_dump() if lvl else None,
            "is_break": bool(lvl and lvl.is_break),
            "display_name": lvl.display_name(current_level_number(snapshot)) if lvl else "—",
        },
        "stats": {
            "active_players": players_count(snapshot),
            "players_start": players_start(snapshot),
            "players_left": players_left(snapshot),
            "players_eliminated": players_eliminated(snapshot),
            "chips_in_play": chips_in_play(snapshot),
            "chips_in_game": chips_in_game(snapshot),
            "average_stack": round(average_stack(snapshot)),
            "rebuys": total_rebuys(snapshot),
            "addons": total_addons(snapshot),
            "total_buyins": fin.total_buyins,
            "gross_pool": round(fin.gross_pool, 2),
            "prize_pool": round(fin.prize_pool, 2),
            "paid_places": fin.paid_places,
        },
        "next_break": brk,
        "next_break_ms": brk["ms_until"] if brk else None,
        "bonus_hand": snapshot.bonus_hand.model_dump(),
        "server_time": now,
    }
