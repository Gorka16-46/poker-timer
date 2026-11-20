"""Тесты расчёта стеков и призового фонда."""

from __future__ import annotations

import pytest

from app import engine
from app.models import Player, TournamentSettings, TournamentSnapshot


def snap_with_players(stacks, buyin=1000, org_percent=0, cash=0):
    players = [
        Player(id=i + 1, name=f"P{i + 1}", seat=i + 1, stack=s)
        for i, s in enumerate(stacks)
    ]
    s = TournamentSnapshot(
        settings=TournamentSettings(
            start_stack=10000,
            buyin=buyin,
            org_percent=org_percent,
            cash_deduction=cash,
        )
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
    def test_prize_pool_no_fees(self):
        s = snap_with_players([10000, 10000, 10000], buyin=1000)
        fin = engine.financials(s)
        assert fin.total_buyins == 3
        assert fin.prize_pool == pytest.approx(3000)

    def test_prize_pool_with_org_percent(self):
        s = snap_with_players([10000] * 10, buyin=1000, org_percent=10)
        fin = engine.financials(s)
        assert fin.gross_pool == pytest.approx(10000)
        assert fin.org_fee == pytest.approx(1000)
        assert fin.prize_pool == pytest.approx(9000)

    def test_prize_pool_with_cash_deduction(self):
        s = snap_with_players([10000] * 10, buyin=1000, cash=500)
        fin = engine.financials(s)
        assert fin.prize_pool == pytest.approx(9500)

    def test_prize_pool_never_negative(self):
        s = snap_with_players([10000, 10000], buyin=1000, cash=100000)
        fin = engine.financials(s)
        assert fin.prize_pool >= 0

    def test_buyins_count_includes_rebuys_and_addons(self):
        s = snap_with_players([10000, 10000], buyin=1000)
        engine.eliminate(s, 1)          # ребай возможен только с нулевым стеком
        engine.rebuy(s, 1)
        engine.addon(s, 2)
        fin = engine.financials(s)
        # У P1: 1 вход + 1 ребай = 2, у P2: 1 вход + 1 аддон = 2 → 4
        assert fin.total_buyins == 4
        assert fin.prize_pool == pytest.approx(4000)

    def test_eliminated_players_still_count_buyins(self):
        s = snap_with_players([10000, 10000, 10000], buyin=1000)
        engine.eliminate(s, 1)
        fin = engine.financials(s)
        # Деньги не уходят из турнира, даже если игрок выбыл
        assert fin.total_buyins == 3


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
        s.settings.rebuy_chips = 50000
        engine.rebuy(s, 1)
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
