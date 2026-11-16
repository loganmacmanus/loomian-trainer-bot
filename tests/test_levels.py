import os

import cv2
import pytest

from loomian_bot.levels import ocr_available, parse_levels, read_levels, target_reached

FRAMES = os.path.join(os.path.dirname(__file__), "frames")
needs_ocr = pytest.mark.skipif(not ocr_available(), reason="tesseract not installed")


def _frame(name):
    img = cv2.imread(os.path.join(FRAMES, name))
    assert img is not None
    return img


def test_parse_levels_basic():
    assert parse_levels("LV55\nLV55\nLv31 +1045 XP\nLV29") == [55, 55, 31, 29]


def test_parse_levels_ocr_confusions():
    assert parse_levels("LV5S") == [55]
    assert parse_levels("LV3O") == [30]
    assert parse_levels("LV32 Level Up! +1045 XP") == [32]


def test_parse_levels_rejects_out_of_range():
    assert parse_levels("LV55S") == []
    assert parse_levels("LV55l") == []
    assert parse_levels("LV5SO") == []
    assert parse_levels("LV0") == []
    assert parse_levels("LV100") == [100]


def test_parse_levels_lvl_prefix():
    assert parse_levels("Lvl 55") == [55]


def test_parse_levels_none():
    assert parse_levels("New Move!") == []


def test_target_reached():
    assert target_reached([55] * 5, 6, 55) is False
    assert target_reached([55, 56, 55, 55, 55, 57], 6, 55) is True
    assert target_reached([55] * 5 + [54], 6, 55) is False
    assert target_reached([], 6, 55) is False
    assert target_reached([555] * 7, 7, 55) is False
    assert target_reached([55] * 6 + [0], 7, 0) is False


@needs_ocr
def test_read_levels_xp_panel():
    # The frame shows 7 party rows (not 6): 55, 55, 31, 29, 31, 29, 30.
    assert read_levels(_frame("xp_panel.png")) == [55, 55, 31, 29, 31, 29, 30]


@needs_ocr
def test_read_levels_in_battle_is_not_a_full_party():
    levels = read_levels(_frame("in_battle.png"))
    assert len(levels) != 7
    assert target_reached(levels, 7, 55) is False


def test_read_levels_without_tesseract(monkeypatch):
    import loomian_bot.levels as lv
    monkeypatch.setattr(lv, "_configure", lambda: False)
    assert lv.read_levels(_frame("xp_panel.png")) == []
    assert lv.ocr_available() is False
