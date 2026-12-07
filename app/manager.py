"""Менеджер турнира: источник истины для всего приложения.

Отвечает за:
- хранение текущего снимка TournamentSnapshot,
- серверный тикер (asyncio-таск), который двигает таймер и рассылает апдейты,
- сериализацию мутаций через asyncio.Lock,
- сохранение на диск после каждого изменения (SQLite),
- рассылку состояния всем WebSocket-клиентам.

Любой клиент видит одно и то же время уровня: клиенты только рисуют.
"""

from __future__ import annotations

import asyncio
import logging
import time

from . import engine
from .config import TICK_INTERVAL
from .generator import generate_structure
from .models import (
    BonusHand,
    Level,
    Player,
    SavedPreset,
    TournamentSettings,
    TournamentSnapshot,
)
from .presets import build_preset
from .storage import Storage

logger = logging.getLogger("poker.manager")


class TournamentManager:
    def __init__(self, storage: Storage) -> None:
        self.storage = storage
        self._snapshot: TournamentSnapshot = TournamentSnapshot()
        self._lock = asyncio.Lock()
        self._subscribers: set[asyncio.Queue] = set()
        self._ticker: asyncio.Task | None = None
        self._last_level_sound_index = -1

    # ------------------------------------------------------------------ #
    # Жизненный цикл
    # ------------------------------------------------------------------ #
    async def init(self) -> None:
        await self.storage.init()
        loaded = await self.storage.load()
        if loaded is not None:
            self._snapshot = loaded
            self._migrate_players_fields()
            logger.info("Состояние восстановлено из БД (%d уровней, %d игроков)",
                        len(loaded.levels), len(loaded.players))
        else:
            # Первый запуск: дефолтный турнир с пресетом «Обычная»
            self._snapshot = self._default_snapshot()

        # Если сервер лежал, а таймер был запущен — «доводим» время до текущего.
        if self._snapshot.timer.is_running:
            self._advance_offline()

        await self.storage.save(self._snapshot)

    def _migrate_players_fields(self) -> None:
        """Разложить старое поле `start_players` на новую пару.

        До ver_1.7 было одно поле: и «сколько игроков», и множитель фишек
        в игре. Теперь их два: изначальное число и оставшееся. В старых
        базах второго нет, поэтому оба берём из старого — иначе при
        первом же запуске счётчик обнулился бы и фишки «исчезли».
        """
        s = self._snapshot.settings
        legacy = int(s.start_players or 0)
        if s.players_start == 0 and legacy > 0:
            s.players_start = legacy
        if s.players_left == 0:
            s.players_left = legacy
        # Вылетевших больше, чем садилось, — значит данные битые: чиним
        if s.players_left > s.players_start:
            s.players_left = s.players_start
        s.start_players = s.players_start

    def _default_snapshot(self) -> TournamentSnapshot:
        levels = build_preset("normal") or []
        start_stack = 20000
        return TournamentSnapshot(
            info={"name": "", "start_stack": start_stack, "start_players": 9},
            settings=TournamentSettings(start_stack=start_stack),
            levels=levels,
            timer={"remaining_ms_at_pause": levels[0].duration_min * 60_000 if levels else 0},
        )

    def _advance_offline(self) -> None:
        """Учесть время, прошедшее без сервера (но не более 6 часов)."""
        timer = self._snapshot.timer
        if timer.running_since is None:
            return
        now = time.time()
        elapsed = now - timer.running_since
        if elapsed > 6 * 3600:
            # Слишком долго — трактуем как «таймер остановлен на последнем уровне»
            timer.running_since = now - (6 * 3600)
        engine.tick(self._snapshot, now)
        logger.info("Таймер продолжен после рестарта, прошло %.1f c", elapsed)

    async def start_ticker(self) -> None:
        if self._ticker is None or self._ticker.done():
            self._ticker = asyncio.create_task(self._tick_loop(), name="poker-ticker")

    async def stop_ticker(self) -> None:
        if self._ticker:
            self._ticker.cancel()
            try:
                await self._ticker
            except asyncio.CancelledError:
                pass
            self._ticker = None

    async def _tick_loop(self) -> None:
        while True:
            try:
                await asyncio.sleep(TICK_INTERVAL)
                async with self._lock:
                    changed = engine.tick(self._snapshot)
                    if changed:
                        self._last_level_sound_index = self._snapshot.timer.level_index
                        await self.storage.save(self._snapshot)
                # Рассылаем апдейт таймера (даже без смены уровня — плавный рендер)
                await self._broadcast({"type": "tick", "state": self.state()})
                if changed:
                    await self._broadcast(
                        {
                            "type": "level_changed",
                            "state": self.state(),
                            "silent": False,
                        }
                    )
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - тикер не должен падать
                logger.exception("Ошибка в тикере турнира")

    # ------------------------------------------------------------------ #
    # Подписки на изменения (WebSocket)
    # ------------------------------------------------------------------ #
    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=20)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subscribers.discard(q)

    async def _broadcast(self, message: dict) -> None:
        dead: list[asyncio.Queue] = []
        for q in list(self._subscribers):
            try:
                q.put_nowait(message)
            except asyncio.QueueFull:
                # Медленный клиент: пропускаем апдейт, но не рвём соединение,
                # у него всё равно есть полный resync по переподключению.
                pass
            except Exception:  # noqa: BLE001
                dead.append(q)
        for q in dead:
            self._subscribers.discard(q)

    # ------------------------------------------------------------------ #
    # Состояние
    # ------------------------------------------------------------------ #
    def state(self) -> dict:
        return engine.build_state(self._snapshot)

    @property
    def snapshot(self) -> TournamentSnapshot:
        return self._snapshot

    async def _commit(self, event_type: str = "state") -> dict:
        """Сохранить и разослать актуальное состояние."""
        await self.storage.save(self._snapshot)
        data = self.state()
        await self._broadcast({"type": event_type, "state": data})
        return data

    # ------------------------------------------------------------------ #
    # Таймер
    # ------------------------------------------------------------------ #
    async def timer_start(self) -> dict:
        async with self._lock:
            engine.start_timer(self._snapshot)
        return await self._commit("timer")

    async def timer_pause(self) -> dict:
        async with self._lock:
            engine.pause_timer(self._snapshot)
        return await self._commit("timer")

    async def timer_stop(self) -> dict:
        async with self._lock:
            engine.stop_timer(self._snapshot)
        return await self._commit("timer")

    async def timer_next(self) -> dict:
        async with self._lock:
            engine.next_level(self._snapshot)
        return await self._commit("level_changed")

    async def timer_prev(self) -> dict:
        async with self._lock:
            engine.prev_level(self._snapshot)
        return await self._commit("level_changed")

    async def timer_adjust(self, delta_min: int) -> dict:
        async with self._lock:
            engine.adjust_time(self._snapshot, delta_min)
        return await self._commit("timer")

    async def timer_goto(self, index: int) -> dict:
        async with self._lock:
            engine.goto_level(self._snapshot, index)
        return await self._commit("level_changed")

    # ------------------------------------------------------------------ #
    # Уровни
    # ------------------------------------------------------------------ #
    async def set_levels(self, levels: list[Level]) -> dict:
        async with self._lock:
            for i, lvl in enumerate(levels, start=1):
                lvl.index = i
            self._snapshot.levels = levels
            # Приводим текущий уровень к валидному индексу
            idx = min(self._snapshot.timer.level_index, max(0, len(levels) - 1))
            engine.goto_level(self._snapshot, idx)
            if not self._snapshot.timer.is_running:
                self._snapshot.timer.remaining_ms_at_pause = engine.level_duration_ms(
                    self._snapshot, idx
                )
        return await self._commit("levels")

    async def apply_preset(self, preset_id: str) -> dict:
        levels = build_preset(preset_id)
        if levels is None:
            raise ValueError(f"Неизвестный пресет: {preset_id}")
        async with self._lock:
            self._snapshot.levels = levels
            self._snapshot.timer.level_index = 0
            self._snapshot.timer.is_running = False
            self._snapshot.timer.running_since = None
            self._snapshot.timer.remaining_ms_at_pause = engine.level_duration_ms(
                self._snapshot, 0
            )
        return await self._commit("levels")

    async def generate(self, players: int, hours: float, start_stack: int,
                       level_minutes: int) -> dict:
        levels = generate_structure(players, hours, start_stack, level_minutes)
        async with self._lock:
            self._snapshot.levels = levels
            self._snapshot.settings.start_stack = start_stack
            self._snapshot.settings.start_players = players
            self._snapshot.timer.level_index = 0
            self._snapshot.timer.is_running = False
            self._snapshot.timer.running_since = None
            self._snapshot.timer.remaining_ms_at_pause = engine.level_duration_ms(
                self._snapshot, 0
            )
        return await self._commit("levels")

    # ------------------------------------------------------------------ #
    # Игроки
    # ------------------------------------------------------------------ #
    async def add_player(self, name: str, seat: int | None = None) -> dict:
        async with self._lock:
            engine.add_player(self._snapshot, name, seat)
        return await self._commit("players")

    async def player_action(self, player_id: int, action: str) -> dict:
        async with self._lock:
            if action == "rebuy":
                # Может бросить ValueError (если у игрока есть фишки)
                engine.rebuy(self._snapshot, player_id)
            elif action == "addon":
                # Может бросить ValueError (если игрок без фишек)
                engine.addon(self._snapshot, player_id)
            elif action == "eliminate":
                engine.eliminate(self._snapshot, player_id)
            elif action == "revive":
                p = self._snapshot.find_player(player_id)
                if p:
                    p.eliminated = False
                    p.stack = self._snapshot.settings.start_stack
            else:
                raise ValueError(f"Неизвестное действие: {action}")
        return await self._commit("players")

    async def update_player(self, player_id: int, name: str | None,
                            seat: int | None, stack: int | None) -> dict:
        async with self._lock:
            p = self._snapshot.find_player(player_id)
            if p is None:
                raise ValueError("Игрок не найден")
            if name is not None:
                p.name = name
            if seat is not None:
                p.seat = seat
            if stack is not None:
                p.stack = max(0, stack)
                p.eliminated = p.stack == 0
        return await self._commit("players")

    async def delete_player(self, player_id: int) -> dict:
        async with self._lock:
            self._snapshot.players = [
                p for p in self._snapshot.players if p.id != player_id
            ]
        return await self._commit("players")

    # ------------------------------------------------------------------ #
    # Счётчики турнира (без поимённой рассадки)
    # ------------------------------------------------------------------ #
    async def set_players_count(self, count: int) -> dict:
        """Сколько игроков за столами (вручную, без имён и мест).

        Совместимость со старым API: считаем, что меняют ИЗНАЧАЛЬНОЕ число.
        Если за столом «осталось» больше нового изначального — подрезаем.
        """
        value = max(0, int(count))
        async with self._lock:
            s = self._snapshot.settings
            s.players_start = value
            s.start_players = value
            if s.players_left > value:
                s.players_left = value
        return await self._commit("settings")

    async def set_players_start(self, count: int) -> dict:
        """Задать изначальное число игроков (влияет на фишки и фонд)."""
        value = max(0, int(count))
        async with self._lock:
            s = self._snapshot.settings
            s.players_start = value
            s.start_players = value
            if s.players_left > value:
                s.players_left = value
        return await self._commit("settings")

    async def set_players_left(self, count: int) -> dict:
        """Задать, сколько игроков осталось в игре.

        На «фишки в игре» НЕ влияет — только на средний стек и на счётчик
        «13/15». Ограничено снизу нулём, сверху — изначальным числом.

        Raises:
            ValueError: в турнире не задано изначальное число игроков
                (иначе непонятно, от чего отсчитывать).
        """
        async with self._lock:
            s = self._snapshot.settings
            start = int(s.players_start or 0)
            if start <= 0:
                raise ValueError(
                    "Сначала укажите, сколько игроков было изначально"
                )
            s.players_left = max(0, min(int(count), start))
        return await self._commit("settings")

    async def player_eliminated(self) -> dict:
        """Вычесть одного выбывшего игрока из числа оставшихся.

        Raises:
            ValueError: если игроков уже не осталось (некуда вычитать).
        """
        async with self._lock:
            s = self._snapshot.settings
            if s.players_left <= 0:
                raise ValueError("В игре уже не осталось игроков")
            s.players_left -= 1
        return await self._commit("settings")

    async def adjust_rebuys(self, delta: int) -> dict:
        """Изменить счётчик ребаев турнира. Влияет на «фишки в игре»."""
        async with self._lock:
            self._snapshot.rebuys = max(0, int(self._snapshot.rebuys or 0) + int(delta))
        return await self._commit("settings")

    async def set_rebuys(self, value: int) -> dict:
        async with self._lock:
            self._snapshot.rebuys = max(0, int(value))
        return await self._commit("settings")

    async def adjust_addons(self, delta: int) -> dict:
        """Изменить счётчик аддонов турнира. Влияет на «фишки в игре»."""
        async with self._lock:
            self._snapshot.addons = max(0, int(self._snapshot.addons or 0) + int(delta))
        return await self._commit("settings")

    async def set_addons(self, value: int) -> dict:
        async with self._lock:
            self._snapshot.addons = max(0, int(value))
        return await self._commit("settings")

    async def set_bonus_hand(
        self,
        rank1: str,
        suit1: str,
        rank2: str,
        suit2: str,
        enabled: bool = True,
    ) -> dict:
        """Бонусная рука дня. На фишки и фонд не влияет — только показ на табло."""
        async with self._lock:
            self._snapshot.bonus_hand = BonusHand(
                rank1=rank1,
                suit1=suit1,
                rank2=rank2,
                suit2=suit2,
                enabled=bool(enabled),
            )
        return await self._commit("settings")

    async def clear_bonus_hand(self) -> dict:
        """Убрать бонусную руку с табло (значение карт сохраняется)."""
        async with self._lock:
            self._snapshot.bonus_hand = self._snapshot.bonus_hand.model_copy(
                update={"enabled": False}
            )
        return await self._commit("settings")

    # ------------------------------------------------------------------ #
    # Пользовательские пресеты структуры (сохраняются между сессиями)
    # ------------------------------------------------------------------ #
    async def list_presets(self) -> list[dict]:
        presets = await self.storage.list_presets()
        return [
            {
                "id": p.id,
                "name": p.name,
                "created_at": p.created_at,
                "levels_count": len(p.levels),
                "levels": [lvl.model_dump() for lvl in p.levels],
            }
            for p in presets
        ]

    async def save_current_as_preset(self, name: str) -> dict:
        """Сохранить текущую структуру уровней как именованный пресет."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Укажите название пресета")
        if not self._snapshot.levels:
            raise ValueError("Структура пуста — нечего сохранять")
        preset = SavedPreset(name=name, levels=list(self._snapshot.levels))
        saved = await self.storage.save_preset(preset)
        logger.info("Пресет «%s» сохранён (id=%s)", saved.name, saved.id)
        return await self._commit("presets")

    async def apply_user_preset(self, preset_id: int) -> dict:
        """Применить сохранённый пресет к текущей структуре."""
        presets = await self.storage.list_presets()
        target = next((p for p in presets if p.id == preset_id), None)
        if target is None:
            raise ValueError(f"Пресет id={preset_id} не найден")
        async with self._lock:
            self._snapshot.levels = list(target.levels)
            self._snapshot.timer.level_index = 0
            self._snapshot.timer.is_running = False
            self._snapshot.timer.running_since = None
            self._snapshot.timer.remaining_ms_at_pause = engine.level_duration_ms(
                self._snapshot, 0
            )
        return await self._commit("levels")

    async def delete_user_preset(self, preset_id: int) -> dict:
        deleted = await self.storage.delete_preset(preset_id)
        if not deleted:
            raise ValueError(f"Пресет id={preset_id} не найден")
        return await self._commit("presets")

    # ------------------------------------------------------------------ #
    # Настройки / турнир
    # ------------------------------------------------------------------ #
    async def update_settings(self, payload: dict) -> dict:
        async with self._lock:
            # rebuy_chips/addon_chips допускают null (= «как стартовый стек»),
            # поэтому передаём их как есть; остальные поля — только не-None.
            nullable = ("rebuy_chips", "addon_chips")
            merged = self._snapshot.settings.model_dump()
            merged.update({
                k: v for k, v in payload.items()
                if v is not None or k in nullable
            })
            self._snapshot.settings = TournamentSettings(**merged)
            # Название сохраняем как есть, в том числе пустым:
            # `if payload.get("name")` не пропускал ввод "", из-за чего
            # старое название оставалось в базе и снова показывалось
            # после перезапуска. Проверяем именно наличие ключа.
            if "name" in payload and payload["name"] is not None:
                self._snapshot.info.name = payload["name"]
            if payload.get("start_stack") is not None:
                self._snapshot.info.start_stack = int(payload["start_stack"])
        return await self._commit("settings")

    async def reset_tournament(self, clear_players: bool = True) -> dict:
        async with self._lock:
            self._snapshot.timer = self._snapshot.timer.model_copy(
                update={
                    "level_index": 0,
                    "is_running": False,
                    "running_since": None,
                    "remaining_ms_at_pause": engine.level_duration_ms(self._snapshot, 0),
                }
            )
            self._snapshot.info.started_at = None
            self._snapshot.rebuys = 0
            self._snapshot.addons = 0
            # Новый турнир — все игроки снова за столом
            self._snapshot.settings.players_left = (
                self._snapshot.settings.players_start
            )
            if clear_players:
                self._snapshot.players = []
                self._snapshot.settings.players_start = 0
                self._snapshot.settings.start_players = 0
                self._snapshot.settings.players_left = 0
        return await self._commit("state")

    # ------------------------------------------------------------------ #
    # Утилиты
    # ------------------------------------------------------------------ #
    def players(self) -> list[Player]:
        return self._snapshot.players
