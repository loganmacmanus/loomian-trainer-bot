import sys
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


def test_read_levels_passes_timeout_and_treats_timeout_as_no_reading(monkeypatch):
    import loomian_bot.levels as lv
    calls = []

    class FakeTess:
        @staticmethod
        def image_to_string(img, config="", timeout=0):
            calls.append(timeout)
            raise RuntimeError("Tesseract process timeout")

    monkeypatch.setattr(lv, "_configure", lambda: True)
    monkeypatch.setattr(lv, "pytesseract", FakeTess)
    assert lv.read_levels(_frame("xp_panel.png")) == []
    assert calls == [5]


@pytest.mark.parametrize("which", ["program_files", "x86", "localappdata"])
def test_configure_finds_tesseract_in_windows_install_folders(monkeypatch, which):
    import loomian_bot.levels as lv

    class Inner:
        tesseract_cmd = "tesseract"

    class FakeTess:
        pytesseract = Inner

    monkeypatch.setenv("LOCALAPPDATA", r"C:\Users\x\AppData\Local")
    expected = {
        "program_files": r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        "x86": r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        "localappdata": os.path.join(r"C:\Users\x\AppData\Local", "Programs",
                                     "Tesseract-OCR", "tesseract.exe"),
    }[which]
    monkeypatch.setattr(lv, "pytesseract", FakeTess)
    monkeypatch.setattr(lv.shutil, "which", lambda name: None)
    monkeypatch.setattr(lv.os.path, "exists", lambda p: p == expected)
    assert lv._configure() is True
    assert Inner.tesseract_cmd == expected


def test_configure_without_any_tesseract(monkeypatch):
    import loomian_bot.levels as lv

    class FakeTess:
        class pytesseract:
            tesseract_cmd = "tesseract"

    monkeypatch.setattr(lv, "pytesseract", FakeTess)
    monkeypatch.setattr(lv.shutil, "which", lambda name: None)
    monkeypatch.setattr(lv.os.path, "exists", lambda p: False)
    assert lv._configure() is False


def test_read_levels_gives_up_after_two_empty_passes(monkeypatch):
    import loomian_bot.levels as lv
    calls = []

    class FakeTess:
        @staticmethod
        def image_to_string(img, config="", timeout=0):
            calls.append(config)
            return "no panel here"

    monkeypatch.setattr(lv, "_configure", lambda: True)
    monkeypatch.setattr(lv, "pytesseract", FakeTess)
    assert lv.read_levels(_frame("in_battle.png")) == []
    assert len(calls) == 2          # not all 6 passes


def test_read_levels_keeps_voting_once_levels_appear(monkeypatch):
    import loomian_bot.levels as lv
    answers = iter(["", "Lv55 Lv31", "Lv55 Lv31", "Lv55 Lv31", "x", "x"])
    calls = []

    class FakeTess:
        @staticmethod
        def image_to_string(img, config="", timeout=0):
            calls.append(config)
            return next(answers)

    monkeypatch.setattr(lv, "_configure", lambda: True)
    monkeypatch.setattr(lv, "pytesseract", FakeTess)
    assert lv.read_levels(_frame("xp_panel.png")) == [55, 31]
    assert len(calls) == 4          # stops at 3 matching votes, as before


@pytest.mark.skipif(sys.platform != "win32", reason="Windows priority classes")
def test_tesseract_starts_below_normal_priority():
    import loomian_bot.levels as lv
    if lv.pytesseract is None:
        pytest.skip("pytesseract missing")
    kwargs = lv.pytesseract.pytesseract.subprocess_args()
    assert kwargs["creationflags"] & lv.BELOW_NORMAL_PRIORITY_CLASS
    assert kwargs["startupinfo"] is not None      # still hidden, as pytesseract does
