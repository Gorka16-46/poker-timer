"""Тесты расчёта стеков и призового фонда."""

from __future__ import annotations

import pytest

from app import engine
from app.models import Player, TournamentSettings, TournamentSnapshot


def snap_with_players(stacks, buyin=1000):
    players = [
        Player(id=i + 1, name=f"P{i + 1}", seat=i + 1, stack=s)
        for i, s in enumerate(stacks)
    ]
    s = TournamentSnapshot(
        settings=TournamentSettings(start_stack=10000, buyin=buyin)
    )
    s.players = players
    return s


class TestAverageStack:
    def test_average_of_active_players(self):
        s = snap_with_players([10000, 10000, 10000])
        assert engine.average_stack(s) == pytest.approx(10000)

    def test_average_uses_only_active(self):
        s = snap_with_players([15000, 5000, 10000])
        # Все активны
        assert engine.average_stack(s) == pytest.approx(10000)
        # Выбывает третий
        engine.eliminate(s, 3)
        assert engine.average_stack(s) == pytest.approx(10000)  # (15000 + 5000) / 2

    def test_chips_in_play_excludes_eliminated(self):
        s = snap_with_players([10000, 10000, 10000])
        engine.eliminate(s, 1)
        assert engine.chips_in_play(s) == 20000


class TestPrizePool:
    """Взносы и фонд считаются по счётчикам панели (игроки + ребаи)."""

    def test_prize_pool_equals_gross(self):
        s = TournamentSnapshot(
            settings=TournamentSettings(start_stack=10000, buyin=1000, players_start=3, players_left=3)
        )
        fin = engine.financials(s)
        assert fin.total_buyins == 3
        assert fin.gross_pool == pytest.approx(3000)
        assert fin.prize_pool == pytest.approx(3000)

    def test_buyins_count_players_and_rebuys(self):
        # 2 игрока + 2 ребая = 4 взноса (аддоны отдельным счётчиком в фонд не входят)
        s = TournamentSnapshot(
            settings=TournamentSettings(start_stack=10000, buyin=1000, players_start=2, players_left=2)
        )
        s.rebuys = 2
        fin = engine.financials(s)
        assert fin.total_buyins == 4
        assert fin.prize_pool == pytest.approx(4000)

    def test_buyins_do_not_depend_on_eliminations(self):
        # Деньги не уходят из турнира: число игроков — это счётчик, а не «живые»
        s = TournamentSnapshot(
            settings=TournamentSettings(start_stack=10000, buyin=1000, players_start=3, players_left=3)
        )
        fin = engine.financials(s)
        assert fin.total_buyins == 3

    def test_financials_without_named_players(self):
        # Режим счётчиков: 8 игроков + 3 ребая = 11 взносов
        s = TournamentSnapshot(
            settings=TournamentSettings(start_stack=10000, buyin=1000, players_start=8, players_left=8)
        )
        s.rebuys = 3
        fin = engine.financials(s)
        assert fin.total_buyins == 11
        assert fin.prize_pool == pytest.approx(11000)


class TestChipsInGame:
    """«Фишки в игре» по формуле А (по выдачам)."""

    def test_players_times_start_stack(self):
        s = TournamentSnapshot(
            settings=TournamentSettings(start_stack=10000, players_start=9, players_left=9)
        )
        assert engine.chips_in_game(s) == 90000

    def test_rebuys_add_rebuy_size(self):
        s = TournamentSnapshot(
            settings=TournamentSettings(start_stack=10000, players_start=9, players_left=9)
        )
        s.rebuys = 4
        # 9 × 10000 + 4 × 10000 = 130000
        assert engine.chips_in_game(s) == 130000

    def test_custom_rebuy_size_affects_chips_and_counter(self):
        s = TournamentSnapshot(
            settings=TournamentSettings(
                start_stack=10000, players_start=9, players_left=9, rebuy_chips=5000
            )
        )
        s.rebuys = 2
        assert engine.chips_in_game(s) == 90000 + 2 * 5000

    def test_addons_add_addon_size(self):
        # Аддон считается как счётчик турнира × размер аддона
        s = TournamentSnapshot(
            settings=TournamentSettings(
                start_stack=10000, players_start=2, players_left=2, addon_chips=15000
            )
        )
        s.addons = 1
        # 2 × 10000 (входы) + 1 × 15000 (аддон)
        assert engine.chips_in_game(s) == 35000

    def test_addons_from_named_players_not_double_counted(self):
        # Докупка поимённому игроку сама по себе НЕ меняет счётчик турнира:
        # счётчик аддонов = 0, значит «фишки в игре» = игроки × стартовый стек
        s = snap_with_players([10000, 10000])
        s.settings.players_start = 2
        s.settings.players_left = 2
        engine.addon(s, 1)                # стек игрока вырос до 20000
        assert s.addons == 0
        assert engine.chips_in_game(s) == 20000

    def test_addon_counter_decoupled_from_player_stacks(self):
        # Руководитель увеличивает счётчик аддонов — только он и влияет
        s = snap_with_players([10000, 10000])
        s.settings.players_start = 2
        s.settings.players_left = 2
        s.addons = 2
        # 2 входа × 10000 + 2 аддона × 10000 = 40000
        assert engine.chips_in_game(s) == 40000

    def test_counter_adjustments_never_negative(self):
        s = TournamentSnapshot(
            settings=TournamentSettings(start_stack=10000, players_start=3, players_left=3)
        )
        s.rebuys = 0
        s.addons = 0
        # Анте и аддоны — счётчики, отрицательных значений быть не может
        assert engine.chips_in_game(s) == 30000

    def test_ante_does_not_change_chips_in_game(self):
        # Анте перекладывается из стека и новых фишек не создаёт
        s = TournamentSnapshot(
            settings=TournamentSettings(start_stack=10000, players_start=5, players_left=5)
        )
        s.levels = [__import__("app.models", fromlist=["Level"]).Level(
            index=1, duration_min=20, sb=100, bb=200, ante=200
        )]
        s.timer.level_index = 0
        assert engine.chips_in_game(s) == 50000

    def test_state_exposes_chips_in_game(self):
        s = TournamentSnapshot(
            settings=TournamentSettings(start_stack=10000, players_start=6, players_left=6)
        )
        s.rebuys = 2
        state = engine.build_state(s)
        assert state["stats"]["chips_in_game"] == 80000
        assert state["stats"]["active_players"] == 6

    def test_players_count_ignores_legacy_named_list(self):
        # Счётчик из панели — главный; оставшийся поимённый список не влияет
        s = snap_with_players([10000, 10000, 10000])
        s.settings.players_start = 99
        s.settings.players_left = 99
        assert engine.players_count(s) == 99
        # Изначальное число отдельно: оно задаёт фишки в игре
        assert engine.players_start(s) == 99


class TestPlayerActions:
    def test_rebuy_requires_zero_stack(self):
        # Ребай при наличии фишек запрещён — нужно использовать аддон
        s = snap_with_players([5000])
        with pytest.raises(ValueError):
            engine.rebuy(s, 1)
        assert s.find_player(1).rebuys == 0

    def test_rebuy_after_bust_sets_start_stack(self):
        s = snap_with_players([5000])
        engine.eliminate(s, 1)            # проиграл все фишки
        p = engine.rebuy(s, 1)
        assert p.stack == 10000           # ровно размер ребая, не «+10000»
        assert p.rebuys == 1
        assert p.eliminated is False

    def test_rebuy_with_zero_stack_not_eliminated(self):
        s = snap_with_players([0])
        p = engine.rebuy(s, 1)
        assert p.stack == 10000
        assert p.eliminated is False

    def test_addon_adds_to_existing_stack(self):
        s = snap_with_players([5000])
        p = engine.addon(s, 1)
        assert p.stack == 15000           # докупка «сверху»
        assert p.addons == 1

    def test_addon_forbidden_when_busted(self):
        s = snap_with_players([5000])
        engine.eliminate(s, 1)
        with pytest.raises(ValueError):
            engine.addon(s, 1)
        assert s.find_player(1).addons == 0

    def test_add_player_gets_start_stack(self):
        s = snap_with_players([])
        p = engine.add_player(s, "Newbie", seat=5)
        assert p.stack == 10000
        assert p.seat == 5
        assert p.entries == 1


class TestRebuyAddonSizes:
    """Настраиваемый размер ребая и аддона (ver_1.1)."""

    def test_default_sizes_equal_start_stack(self):
        s = snap_with_players([10000])
        assert engine.rebuy_chips(s) == 10000
        assert engine.addon_chips(s) == 10000

    def test_custom_rebuy_size_sets_stack(self):
        s = snap_with_players([0])
        s.settings.rebuy_chips = 5000
        p = engine.rebuy(s, 1)
        assert p.stack == 5000            # ровно размер ребая
        assert p.rebuys == 1

    def test_custom_addon_size(self):
        s = snap_with_players([3000])
        s.settings.addon_chips = 20000
        p = engine.addon(s, 1)
        assert p.stack == 23000
        assert p.addons == 1

    def test_rebuy_can_be_zero_size(self):
        s = snap_with_players([0])
        s.settings.rebuy_chips = 0
        p = engine.rebuy(s, 1)
        assert p.stack == 0
        assert p.rebuys == 1
        assert p.eliminated is True      # нулевой ребай не возвращает в игру

    def test_financials_count_only_buyins_not_chips(self):
        # Размер ребая не влияет на деньги: считается один взнос за ребай
        s = snap_with_players([0], buyin=1000)
        s.settings.players_start = 1
        s.settings.players_left = 1
        s.settings.rebuy_chips = 50000
        engine.rebuy(s, 1)
        s.rebuys = 1
        fin = engine.financials(s)
        assert fin.total_buyins == 2
        assert fin.prize_pool == pytest.approx(2000)

    def test_state_exposes_chip_sizes(self):
        s = snap_with_players([1000])
        s.settings.rebuy_chips = 7500
        s.settings.addon_chips = None
        state = engine.build_state(s)
        assert state["chips"]["rebuy"] == 7500
        assert state["chips"]["addon"] == 10000

    def test_eliminate_zeroes_stack(self):
        s = snap_with_players([5000, 5000])
        p = engine.eliminate(s, 1)
        assert p.stack == 0
        assert p.eliminated is True

    def test_add_player_gets_start_stack(self):
        s = snap_with_players([])
        p = engine.add_player(s, "Newbie", seat=5)
        assert p.stack == 10000
        assert p.seat == 5
        assert p.entries == 1


class TestBuildState:
    def test_build_state_contains_computed_fields(self):
        s = snap_with_players([10000, 10000])
        s.settings.players_start = 2
        s.settings.players_left = 2
        state = engine.build_state(s)
        assert "stats" in state
        assert state["stats"]["active_players"] == 2
        assert state["stats"]["average_stack"] == 10000
        assert state["stats"]["prize_pool"] == 2000

    def test_build_state_timer_remaining(self):
        s = snap_with_players([10000])
        s.levels = [__import__("app.models", fromlist=["Level"]).Level(
            index=1, duration_min=10, sb=100, bb=200
        )]
        s.timer.remaining_ms_at_pause = 300_000
        state = engine.build_state(s)
        assert state["timer"]["remaining_s"] == 300
