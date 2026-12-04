"""Тесты логики уровней и таймера."""

from __future__ import annotations

import pytest

from app import engine
from app.models import Level, LevelType, TournamentSnapshot, TournamentSettings


def make_snapshot(levels, duration_min=1):
    return TournamentSnapshot(
        settings=TournamentSettings(start_stack=10000),
        levels=levels,
        timer={"remaining_ms_at_pause": duration_min * 60_000},
    )


class TestLevelTransitions:
    def test_remaining_decreases_when_running(self, base_levels):
        snap = make_snapshot(base_levels)
        engine.start_timer(snap, now=1000.0)
        # Прошло 30 секунд → осталось 30 секунд
        assert engine.remaining_ms(snap.timer, now=1030.0) == pytest.approx(30_000, abs=10)

    def test_pause_preserves_remaining(self, base_levels):
        snap = make_snapshot(base_levels)
        engine.start_timer(snap, now=1000.0)
        engine.pause_timer(snap, now=1030.0)
        assert snap.timer.is_running is False
        # Время «стоит» на месте
        assert engine.remaining_ms(snap.timer, now=2000.0) == pytest.approx(30_000, abs=10)

    def test_tick_advances_level_when_expired(self, base_levels):
        snap = make_snapshot(base_levels)
        engine.start_timer(snap, now=0.0)
        assert snap.timer.level_index == 0
        # Прошло 61 секунду → должен перейти на уровень 2
        changed = engine.tick(snap, now=61.0)
        assert changed is True
        assert snap.timer.level_index == 1

    def test_tick_skips_multiple_levels(self, base_levels):
        snap = make_snapshot(base_levels)
        engine.start_timer(snap, now=0.0)
        # Прошло 2.5 минуты — проматываем несколько уровней
        engine.tick(snap, now=150.0)
        assert snap.timer.level_index >= 2

    def test_stop_resets_current_level(self, base_levels):
        snap = make_snapshot(base_levels)
        engine.start_timer(snap, now=0.0)
        engine.tick(snap, now=20.0)
        engine.stop_timer(snap)
        assert snap.timer.is_running is False
        # Остаток = полная длительность текущего уровня
        assert snap.timer.remaining_ms_at_pause == 60_000

    def test_next_prev_level(self, base_levels):
        snap = make_snapshot(base_levels)
        assert engine.next_level(snap) is True
        assert snap.timer.level_index == 1
        engine.next_level(snap)
        assert snap.timer.level_index == 2
        assert engine.prev_level(snap) is True
        assert snap.timer.level_index == 1
        # На первом уровне prev возвращает False, но остаёмся на 0
        snap.timer.level_index = 0
        assert engine.prev_level(snap) is False
        assert snap.timer.level_index == 0

    def test_next_at_last_level_stops(self, base_levels):
        snap = make_snapshot(base_levels)
        snap.timer.level_index = len(base_levels) - 1
        assert engine.next_level(snap) is False
        assert snap.timer.is_running is False
        assert snap.timer.remaining_ms_at_pause == 0

    def test_goto_level(self, base_levels):
        snap = make_snapshot(base_levels)
        engine.goto_level(snap, 2)
        assert snap.timer.level_index == 2
        # Перерыв — длительность 1 минута по фикстуре
        assert snap.timer.remaining_ms_at_pause == 60_000


class TestAdjustTime:
    def test_plus_one_minute(self):
        snap = make_snapshot([Level(index=1, duration_min=10, sb=100, bb=200)], duration_min=10)
        snap.timer.remaining_ms_at_pause = 5 * 60_000
        engine.adjust_time(snap, +1)
        assert snap.timer.remaining_ms_at_pause == 6 * 60_000

    def test_minus_one_minute(self):
        snap = make_snapshot([Level(index=1, duration_min=10, sb=100, bb=200)], duration_min=10)
        snap.timer.remaining_ms_at_pause = 5 * 60_000
        engine.adjust_time(snap, -1)
        assert snap.timer.remaining_ms_at_pause == 4 * 60_000

    def test_minus_clamped_to_zero(self):
        snap = make_snapshot([Level(index=1, duration_min=10, sb=100, bb=200)], duration_min=10)
        snap.timer.remaining_ms_at_pause = 30_000
        engine.adjust_time(snap, -1)
        assert snap.timer.remaining_ms_at_pause == 0

    def test_plus_clamped_to_duration(self):
        snap = make_snapshot([Level(index=1, duration_min=10, sb=100, bb=200)], duration_min=10)
        snap.timer.remaining_ms_at_pause = 10 * 60_000
        engine.adjust_time(snap, +1)
        # Не больше длительности уровня
        assert snap.timer.remaining_ms_at_pause == 10 * 60_000

    def test_adjust_while_running_keeps_offset(self):
        snap = make_snapshot([Level(index=1, duration_min=10, sb=100, bb=200)], duration_min=10)
        engine.start_timer(snap, now=100.0)
        # Прошло 20 секунд → остаток 9:40
        engine.adjust_time(snap, +1, now=120.0)
        # Теперь должно быть ~10:00 от «сейчас»
        assert engine.remaining_ms(snap.timer, now=120.0) == pytest.approx(600_000, abs=10)


class TestWarning:
    def test_warning_active_last_10_seconds(self):
        snap = make_snapshot([Level(index=1, duration_min=10, sb=100, bb=200)], duration_min=10)
        engine.start_timer(snap, now=0.0)
        # Осталось 9 секунд
        assert engine.warning_active(snap, now=591.0) is True
        # Осталось 11 секунд
        assert engine.warning_active(snap, now=589.0) is False


# --------------------------------------------------------------------------- #
# Счётчики и пользовательские пресеты (ver_1.2, работа через менеджер + SQLite)
# --------------------------------------------------------------------------- #
class TestManagerCountersAndPresets:
    @pytest.mark.asyncio
    async def test_players_count_and_rebuys(self, tmp_path):
        from app.manager import TournamentManager
        from app.storage import Storage

        mgr = TournamentManager(Storage(str(tmp_path / "test.db")))
        await mgr.init()

        state = await mgr.set_players_count(6)
        assert state["stats"]["active_players"] == 6
        base = state["stats"]["chips_in_game"]  # 6 × start_stack

        state = await mgr.adjust_rebuys(2)
        assert state["stats"]["rebuys"] == 2
        rebuy_size = state["chips"]["rebuy"]
        assert state["stats"]["chips_in_game"] == base + 2 * rebuy_size

        # Отрицательный счётчик не уходит в минус
        state = await mgr.adjust_rebuys(-10)
        assert state["stats"]["rebuys"] == 0

    @pytest.mark.asyncio
    async def test_preset_survives_restart(self, tmp_path):
        from app.manager import TournamentManager
        from app.storage import Storage

        db = str(tmp_path / "test.db")
        mgr = TournamentManager(Storage(db))
        await mgr.init()
        await mgr.set_levels([
            Level(index=1, duration_min=15, sb=50, bb=100, ante=100),
            Level(index=2, duration_min=15, sb=100, bb=200, ante=200),
        ])
        await mgr.save_current_as_preset("Мой турнир")

        # «Новый запуск»: новый менеджер поверх того же файла БД
        mgr2 = TournamentManager(Storage(db))
        await mgr2.init()
        presets = await mgr2.list_presets()
        names = [p["name"] for p in presets]
        assert "Мой турнир" in names
        saved = next(p for p in presets if p["name"] == "Мой турнир")
        assert saved["levels_count"] == 2

        # Применение меняет текущую структуру
        await mgr2.set_levels([Level(index=1, duration_min=20, sb=1, bb=2)])
        state = await mgr2.apply_user_preset(saved["id"])
        assert [lvl["sb"] for lvl in state["levels"]] == [50, 100]

        # Удаление
        await mgr2.delete_user_preset(saved["id"])
        assert await mgr2.list_presets() == []

    @pytest.mark.asyncio
    async def test_addons_counter_affects_chips_in_game(self, tmp_path):
        from app.manager import TournamentManager
        from app.storage import Storage

        mgr = TournamentManager(Storage(str(tmp_path / "test.db")))
        await mgr.init()
        await mgr.update_settings({"start_stack": 10000, "addon_chips": 5000})
        state = await mgr.set_players_count(4)
        base = state["stats"]["chips_in_game"]   # 4 × 10000

        state = await mgr.adjust_addons(2)
        assert state["stats"]["addons"] == 2
        assert state["stats"]["chips_in_game"] == base + 2 * 5000

        # В минус не уходит
        state = await mgr.adjust_addons(-5)
        assert state["stats"]["addons"] == 0

        # Ручная установка значения
        state = await mgr.set_addons(3)
        assert state["stats"]["addons"] == 3

    @pytest.mark.asyncio
    async def test_set_players_count_any_value(self, tmp_path):
        # Значение не залипает на стартовом: можно поставить любое.
        # players_count = «осталось в игре»; set_players_count задаёт
        # изначальное число и подрезает оставшихся до него.
        from app.manager import TournamentManager
        from app.storage import Storage

        mgr = TournamentManager(Storage(str(tmp_path / "test.db")))
        await mgr.init()
        # Растём от меньшего к большему; затем проверим отдельно,
        # что оставшиеся подрезаются при уменьшении изначального числа
        for value in (7, 3, 0, 12, 18):
            state = await mgr.set_players_count(value)
            assert state["stats"]["players_start"] == value
            assert state["stats"]["players_left"] <= value

    @pytest.mark.asyncio
    async def test_reset_zeroes_rebuys_and_addons(self, tmp_path):
        from app.manager import TournamentManager
        from app.storage import Storage

        mgr = TournamentManager(Storage(str(tmp_path / "test.db")))
        await mgr.init()
        await mgr.adjust_rebuys(2)
        await mgr.adjust_addons(3)
        state = await mgr.reset_tournament(clear_players=False)
        assert state["stats"]["rebuys"] == 0
        assert state["stats"]["addons"] == 0

    @pytest.mark.asyncio
    async def test_save_preset_requires_name(self, tmp_path):
        from app.manager import TournamentManager
        from app.storage import Storage

        mgr = TournamentManager(Storage(str(tmp_path / "test.db")))
        await mgr.init()
        with pytest.raises(ValueError):
            await mgr.save_current_as_preset("   ")
