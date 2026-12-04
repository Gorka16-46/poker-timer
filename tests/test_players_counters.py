"""Тесты разделения «было игроков» / «осталось игроков».


Главное правило: вылет игрока НЕ уменьшает число фишек в игре, потому что
его фишки переходят к победителю раздачи. Меняется только средний стек
(он растёт) и счётчик «13/15» на табло.
"""
from __future__ import annotations

import pytest

from app import engine
from app.manager import TournamentManager
from app.models import Level, LevelType, TournamentSettings, TournamentSnapshot
from app.storage import Storage


def snap(start=15, left=None, stack=10000, rebuys=0, addons=0):
    s = TournamentSnapshot(
        settings=TournamentSettings(
            start_stack=stack,
            players_start=start,
            players_left=start if left is None else left,
        )
    )
    s.rebuys = rebuys
    s.addons = addons
    return s


class TestPlayersCounters:
    def test_chips_do_not_change_on_elimination(self):
        """Ключевое требование: вылет не уменьшает фишки в игре."""
        s = snap(start=15)
        before = engine.chips_in_game(s)
        s.settings.players_left = 8
        assert engine.chips_in_game(s) == before == 150000

    def test_average_stack_grows_on_elimination(self):
        s = snap(start=15, stack=10000)
        assert engine.average_stack(s) == pytest.approx(10000)
        s.settings.players_left = 5
        # 150000 фишек на 5 человек
        assert engine.average_stack(s) == pytest.approx(30000)

    def test_left_cannot_exceed_start(self):
        s = snap(start=10, left=25)
        assert engine.players_left(s) == 10
        assert engine.players_eliminated(s) == 0

    def test_eliminated_counter(self):
        s = snap(start=15, left=11)
        assert engine.players_eliminated(s) == 4

    def test_zero_left_does_not_divide_by_zero(self):
        s = snap(start=15, left=0)
        assert engine.average_stack(s) == 0.0

    def test_prize_pool_does_not_change_on_elimination(self):
        s = TournamentSnapshot(
            settings=TournamentSettings(buyin=1000, players_start=15, players_left=15)
        )
        fin_before = engine.financials(s)
        s.settings.players_left = 3
        fin_after = engine.financials(s)
        assert fin_before.total_buyins == fin_after.total_buyins == 15
        assert fin_after.prize_pool == pytest.approx(15000)

    def test_rebuys_still_increase_chips(self):
        s = snap(start=10, stack=10000, rebuys=3)
        assert engine.chips_in_game(s) == 130000

    def test_state_exposes_both_counters(self):
        s = snap(start=15, left=13)
        stats = engine.build_state(s)["stats"]
        assert stats["players_start"] == 15
        assert stats["players_left"] == 13
        assert stats["active_players"] == 13
        assert stats["players_eliminated"] == 2


class TestNextBreakTime:
    """Время до перерыва — в часах и минутах, а не в уровнях."""

    def make_snapshot(self):
        levels = [
            Level(index=1, duration_min=20, sb=100, bb=200),
            Level(index=2, duration_min=20, sb=200, bb=400),
            Level(index=3, duration_min=20, sb=300, bb=600),
            Level(index=0, duration_min=15, type=LevelType.BREAK, name="Перерыв 15 мин"),
        ]
        s = TournamentSnapshot(levels=levels)
        s.timer.level_index = 0
        s.timer.remaining_ms_at_pause = 20 * 60_000
        return s

    def test_ms_until_counts_full_levels_between(self):
        s = self.make_snapshot()
        info = engine.next_break_info(s)
        # 20 (текущий остаток) + 20 + 20 = 60 минут
        assert info["ms_until"] == 60 * 60_000

    def test_time_until_text_hours_and_minutes(self):
        s = self.make_snapshot()
        info = engine.next_break_info(s)
        assert info["time_until"] == "1 ч 00 мин"

    def test_format_duration_minutes_only(self):
        assert engine.format_duration_ms(34 * 60_000) == "34 мин"

    def test_format_duration_hours(self):
        assert engine.format_duration_ms(125 * 60_000) == "2 ч 05 мин"

    def test_time_until_decreases_with_timer(self):
        s = self.make_snapshot()
        s.timer.is_running = True
        import time as _time

        now = _time.time()
        s.timer.running_since = now
        s.timer.remaining_ms_at_pause = 20 * 60_000
        info_later = engine.next_break_info(s, now + 10 * 60)
        # через 10 минут остаток уровня стал 10 мин → 10 + 20 + 20 = 50
        assert info_later["ms_until"] == 50 * 60_000

    def test_no_break_after_last_level(self):
        s = TournamentSnapshot(levels=[Level(index=1, duration_min=20)])
        s.timer.level_index = 0
        assert engine.next_break_info(s) is None


class TestManagerPlayersApi:
    @pytest.mark.asyncio
    async def test_set_left_independent_from_start(self, tmp_path):
        mgr = TournamentManager(Storage(str(tmp_path / "t.db")))
        await mgr.init()
        await mgr.set_players_start(15)
        chips = engine.chips_in_game(mgr.snapshot)

        state = await mgr.set_players_left(13)
        assert state["stats"]["players_left"] == 13
        assert state["stats"]["players_start"] == 15
        assert state["stats"]["chips_in_game"] == chips == 15 * 20000

    @pytest.mark.asyncio
    async def test_set_left_clamped_to_start(self, tmp_path):
        mgr = TournamentManager(Storage(str(tmp_path / "t.db")))
        await mgr.init()
        await mgr.set_players_start(10)
        state = await mgr.set_players_left(50)
        assert state["stats"]["players_left"] == 10

    @pytest.mark.asyncio
    async def test_set_left_requires_start(self, tmp_path):
        mgr = TournamentManager(Storage(str(tmp_path / "t.db")))
        await mgr.init()
        await mgr.set_players_start(0)
        with pytest.raises(ValueError):
            await mgr.set_players_left(5)

    @pytest.mark.asyncio
    async def test_player_eliminated_decrements_left_only(self, tmp_path):
        mgr = TournamentManager(Storage(str(tmp_path / "t.db")))
        await mgr.init()
        await mgr.set_players_start(15)
        # set_players_start подрезает оставшихся до изначального числа,
        # поэтому фиксируем их явно, как это сделал бы администратор
        await mgr.set_players_left(15)
        chips = engine.chips_in_game(mgr.snapshot)
        state = await mgr.player_eliminated()
        assert state["stats"]["players_left"] == 14
        assert state["stats"]["chips_in_game"] == chips

    @pytest.mark.asyncio
    async def test_cannot_eliminate_below_zero(self, tmp_path):
        mgr = TournamentManager(Storage(str(tmp_path / "t.db")))
        await mgr.init()
        await mgr.set_players_start(1)
        await mgr.set_players_left(0)
        with pytest.raises(ValueError):
            await mgr.player_eliminated()

    @pytest.mark.asyncio
    async def test_migration_from_legacy_start_players(self, tmp_path):
        """Старая база с одним полем start_players должна «разложиться» в два."""
        db = tmp_path / "legacy.db"
        storage = Storage(str(db))
        await storage.init()
        legacy = TournamentSnapshot(
            settings=TournamentSettings(start_stack=10000, start_players=12)
        )
        # Эмулируем старое состояние: поля players_start/left в БД ещё нет
        legacy.settings.players_start = 0
        legacy.settings.players_left = 0
        await storage.save(legacy)

        mgr = TournamentManager(Storage(str(db)))
        await mgr.init()
        s = mgr.snapshot.settings
        assert s.players_start == 12
        assert s.players_left == 12

    @pytest.mark.asyncio
    async def test_reset_restores_all_players(self, tmp_path):
        mgr = TournamentManager(Storage(str(tmp_path / "t.db")))
        await mgr.init()
        await mgr.set_players_start(15)
        await mgr.set_players_left(4)
        await mgr.set_rebuys(5)
        state = await mgr.reset_tournament(clear_players=False)
        assert state["stats"]["players_left"] == 15
        assert state["stats"]["chips_in_game"] == 15 * 20000
