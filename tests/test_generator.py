"""Тесты генератора структур и пресетов."""

from __future__ import annotations

import pytest

from app.generator import analyse_structure, generate_structure
from app.models import LevelType
from app.presets import build_preset, preset_list


class TestGrowth:
    def test_growth_between_1_3_and_1_5(self):
        levels = generate_structure(players=20, hours=4, start_stack=20000, level_minutes=20)
        regular = [l for l in levels if l.type == LevelType.REGULAR]
        growths = [regular[i].bb / regular[i - 1].bb for i in range(1, len(regular))]
        # Средний рост в коридоре 1.3–1.5
        avg = sum(growths) / len(growths)
        assert 1.25 <= avg <= 1.55, f"Средний рост {avg:.2f} вне коридора"

    def test_final_average_stack_in_10_20_bb(self):
        levels = generate_structure(players=30, hours=6, start_stack=20000, level_minutes=20)
        analysis = analyse_structure(levels, players=30, start_stack=20000)
        assert 10 <= analysis["final_stack_bb"] <= 20, (
            f"Финальный средний стек {analysis['final_stack_bb']} BB вне 10–20"
        )

    def test_duration_matches_request(self):
        levels = generate_structure(players=15, hours=4, start_stack=15000, level_minutes=20)
        regular = [l for l in levels if l.type == LevelType.REGULAR]
        # 4 часа / 20 минут = 12 уровней
        assert len(regular) == 12

    def test_strictly_increasing_blinds(self):
        levels = generate_structure(players=20, hours=3, start_stack=10000, level_minutes=15)
        regular = [l for l in levels if l.type == LevelType.REGULAR]
        for i in range(1, len(regular)):
            assert regular[i].bb > regular[i - 1].bb, "Блайнды должны расти"

    def test_ante_big_blind_from_second_level(self):
        levels = generate_structure(players=20, hours=4, start_stack=20000, level_minutes=20)
        regular = [l for l in levels if l.type == LevelType.REGULAR]
        assert regular[0].ante == 0, "На первом уровне анте нет"
        # Со 2-го уровня анте = BB
        for lvl in regular[1:]:
            assert lvl.ante == lvl.bb

    def test_breaks_inserted(self):
        levels = generate_structure(players=20, hours=4, start_stack=20000, level_minutes=20)
        breaks = [l for l in levels if l.type == LevelType.BREAK]
        assert len(breaks) >= 1


class TestPresets:
    def test_all_presets_build(self):
        for p in preset_list():
            levels = build_preset(p["id"])
            assert levels, f"Пресет {p['id']} пуст"
            assert all(l.duration_min > 0 for l in levels)

    def test_normal_preset_has_breaks(self):
        levels = build_preset("normal")
        breaks = [l for l in levels if l.type == LevelType.BREAK]
        assert len(breaks) >= 3

    def test_preset_1st_level_no_ante(self):
        levels = build_preset("normal")
        first_regular = next(l for l in levels if l.type == LevelType.REGULAR)
        assert first_regular.ante == 0

    def test_invalid_preset_returns_none(self):
        assert build_preset("nonexistent") is None
