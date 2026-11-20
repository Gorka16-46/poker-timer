"""Общие фикстуры для тестов."""

from __future__ import annotations

import pytest

from app.models import Level, LevelType, Player, TournamentSettings, TournamentSnapshot


@pytest.fixture
def base_levels() -> list[Level]:
    return [
        Level(index=1, duration_min=1, sb=100, bb=200, ante=0),
        Level(index=2, duration_min=1, sb=100, bb=200, ante=200),
        Level(index=3, duration_min=1, sb=0, bb=0, ante=0, type=LevelType.BREAK, name="Перерыв 1 мин"),
        Level(index=4, duration_min=1, sb=200, bb=400, ante=400),
    ]


@pytest.fixture
def snapshot(base_levels) -> TournamentSnapshot:
    return TournamentSnapshot(
        settings=TournamentSettings(start_stack=10000, buyin=1000),
        levels=base_levels,
        timer={"remaining_ms_at_pause": 60_000},
    )


@pytest.fixture
def players_snapshot(snapshot) -> TournamentSnapshot:
    snapshot.players = [
        Player(id=1, name="Alice", seat=1, stack=10000),
        Player(id=2, name="Bob", seat=2, stack=10000),
        Player(id=3, name="Carol", seat=3, stack=10000),
    ]
    return snapshot
