"""Тесты бонусной руки дня: модель, менеджер, API, влияние на фишки."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.engine import build_state, chips_in_game
from app.manager import TournamentManager
from app.models import BonusHand, TournamentSnapshot
from app.storage import Storage


@pytest.mark.asyncio
async def test_bonus_hand_default_is_disabled():
    snap = TournamentSnapshot()
    assert snap.bonus_hand.enabled is False
    assert build_state(snap)["bonus_hand"]["enabled"] is False


@pytest.mark.asyncio
async def test_set_and_clear_bonus_hand(tmp_path):
    mgr = TournamentManager(Storage(str(tmp_path / "t.db")))
    await mgr.init()

    state = await mgr.set_bonus_hand("A", "c", "K", "d", True)
    hand = state["bonus_hand"]
    assert (hand["rank1"], hand["suit1"], hand["rank2"], hand["suit2"]) == ("A", "c", "K", "d")
    assert hand["enabled"] is True

    state = await mgr.clear_bonus_hand()
    assert state["bonus_hand"]["enabled"] is False
    # Карты остаются, чтобы их можно было показать снова одним нажатием
    assert state["bonus_hand"]["rank1"] == "A"


@pytest.mark.asyncio
async def test_bonus_hand_does_not_affect_chips(tmp_path):
    mgr = TournamentManager(Storage(str(tmp_path / "t.db")))
    await mgr.init()
    await mgr.set_players_count(9)
    before = chips_in_game(mgr.snapshot)

    await mgr.set_bonus_hand("A", "c", "K", "d", True)
    assert chips_in_game(mgr.snapshot) == before

    state = await mgr.set_rebuys(3)
    assert state["stats"]["chips_in_game"] == before + 3 * mgr.snapshot.settings.start_stack


def test_api_bonus_hand_validation_and_flow(tmp_path, monkeypatch):
    """Полный путь через HTTP: валидация карт и отображение в состоянии."""
    from app import main as app_main

    storage = Storage(str(tmp_path / "t.db"))

    async def fake_lifespan_manager():
        mgr = TournamentManager(storage)
        await mgr.init()
        return mgr

    import asyncio

    mgr = asyncio.run(fake_lifespan_manager())
    app_main.app.state.manager = mgr
    client = TestClient(app_main.app)

    ok = client.post(
        "/api/bonus-hand",
        json={"rank1": "A", "suit1": "c", "rank2": "K", "suit2": "d"},
    )
    assert ok.status_code == 200
    assert ok.json()["snapshot"]["bonus_hand"]["enabled"] is True

    bad_rank = client.post(
        "/api/bonus-hand",
        json={"rank1": "X", "suit1": "c", "rank2": "K", "suit2": "d"},
    )
    assert bad_rank.status_code == 400

    bad_suit = client.post(
        "/api/bonus-hand",
        json={"rank1": "A", "suit1": "z", "rank2": "K", "suit2": "d"},
    )
    assert bad_suit.status_code == 400

    cleared = client.post("/api/bonus-hand/clear")
    assert cleared.status_code == 200
    assert cleared.json()["snapshot"]["bonus_hand"]["enabled"] is False
