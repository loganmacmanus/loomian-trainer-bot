from pathlib import Path

import cv2
import pytest

from loomian_bot import moves
from loomian_bot.levels import ocr_available
from loomian_bot.states import DEFAULT_TEMPLATE_DIR, State, Templates, classify
from loomian_bot.vision import Match

FRAMES = Path(__file__).parent / "frames"

# Button boxes (x0, y0, x1, y1) in tests/frames/move_list.png (1920x1008)
MEGA_PUNCH = (1410, 680, 1870, 790)
SHARPEN = (1410, 808, 1885, 920)
DARK_SURGE = (615, 808, 1085, 920)
CANCEL = (1015, 868, 1485, 980)

A = Match(1, 1, 10, 10, 0.9, 1.0)
B = Match(2, 2, 10, 10, 0.9, 1.0)
C = Match(3, 3, 10, 10, 0.9, 1.0)

needs_ocr = pytest.mark.skipif(not ocr_available(), reason="Tesseract not installed")


@pytest.fixture(scope="module")
def t():
    return Templates.load()


def frame(name):
    img = cv2.imread(str(FRAMES / name))
    assert img is not None, name
    return img


def inside(pt, box):
    x, y = pt
    x0, y0, x1, y1 = box
    return x0 <= x <= x1 and y0 <= y <= y1


def scaled(box, k):
    return tuple(v * k for v in box)


# --- names ------------------------------------------------------------------------

def test_slug():
    assert moves.slug("Mega Punch") == "mega_punch"
    assert moves.slug("  Dark   Surge ") == "dark_surge"
    assert moves.slug("U-Turn!") == "u_turn"


def test_fuzzy_name_match():
    assert moves.best_move([("Mega Punh", A), ("Rest", B)], "Mega Punch") is A


def test_no_match_returns_none():
    assert moves.best_move([("Rest", B), ("Wait", C)], "Mega Punch") is None
    assert moves.best_move([], "Mega Punch") is None


def test_best_move_is_case_insensitive_and_picks_closest():
    buttons = [("MEGA PUNCH", A), ("Mega Punc", B), ("Rest", C)]
    assert moves.best_move(buttons, "mega punch") is A
    assert moves.best_move([("Dark", A), ("Dark Surge", B)], "dark surge") is B


def test_best_move_min_ratio():
    assert moves.best_move([("Sharp", A)], "Sharpen", min_ratio=0.95) is None
    assert moves.best_move([("Sharp", A)], "Sharpen", min_ratio=0.8) is A


# --- detection --------------------------------------------------------------------

def test_move_list_detected_by_cancel(t):
    state, m = classify(frame("move_list.png"), t)
    assert state is State.MOVE_LIST
    assert inside(m.center, CANCEL)


# --- find_move on the real frame ----------------------------------------------------

def test_find_move_mega_punch_real_frame(t):
    screen = frame("move_list.png")
    _, cancel = classify(screen, t)
    m = moves.find_move(screen, cancel, "Mega Punch", DEFAULT_TEMPLATE_DIR)
    assert m is not None
    assert inside(m.center, MEGA_PUNCH)


def test_find_move_template_fallback_without_ocr(t, monkeypatch):
    monkeypatch.setattr(moves, "read_move_buttons", lambda screen, cancel: [])
    screen = frame("move_list.png")
    _, cancel = classify(screen, t)
    m = moves.find_move(screen, cancel, "Mega Punch", DEFAULT_TEMPLATE_DIR)
    assert m is not None and inside(m.center, MEGA_PUNCH)


def test_find_move_uses_move_slug_template(t, tmp_path, monkeypatch):
    monkeypatch.setattr(moves, "read_move_buttons", lambda screen, cancel: [])
    screen = frame("move_list.png")
    x0, y0, x1, y1 = SHARPEN
    cv2.imwrite(str(tmp_path / "move_sharpen.png"), screen[y0 + 5:y1 - 5, x0 + 40:x1 - 40])
    _, cancel = classify(screen, t)
    m = moves.find_move(screen, cancel, "Sharpen", tmp_path)
    assert m is not None and inside(m.center, SHARPEN)


def test_find_move_unknown_move_without_template_is_none(t, tmp_path, monkeypatch):
    monkeypatch.setattr(moves, "read_move_buttons", lambda screen, cancel: [])
    screen = frame("move_list.png")
    _, cancel = classify(screen, t)
    assert moves.find_move(screen, cancel, "Hyper Beam", tmp_path) is None


def test_find_move_tiny_screen_is_none():
    import numpy as np
    blank = np.zeros((10, 10, 3), np.uint8)
    assert moves.find_move(blank, Match(100, 200, 40, 20, 0.95, 1.0), "Mega Punch") is None


@needs_ocr
def test_read_move_buttons_real_frame(t):
    screen = frame("move_list.png")
    _, cancel = classify(screen, t)
    buttons = moves.read_move_buttons(screen, cancel)
    names = {text for text, _ in buttons}
    for want in ("Mega Punch", "Spare", "Wait", "Rest", "Dark Surge", "Sharpen"):
        assert want in names, buttons


@needs_ocr
@pytest.mark.parametrize("name,box", [("Sharpen", SHARPEN), ("dark surge", DARK_SURGE),
                                      ("Mega Punch", MEGA_PUNCH)])
def test_find_move_by_ocr_real_frame(t, tmp_path, name, box):
    screen = frame("move_list.png")
    _, cancel = classify(screen, t)
    m = moves.find_move(screen, cancel, name, tmp_path)   # empty dir: OCR only
    assert m is not None and inside(m.center, box)


@needs_ocr
def test_find_move_by_ocr_resized_to_1280(t, tmp_path):
    screen = frame("move_list.png")
    k = 1280 / 1920
    small = cv2.resize(screen, (1280, round(screen.shape[0] * k)), interpolation=cv2.INTER_AREA)
    state, cancel = classify(small, t)
    assert state is State.MOVE_LIST
    m = moves.find_move(small, cancel, "Sharpen", tmp_path)
    assert m is not None and inside(m.center, scaled(SHARPEN, k))


def test_ocr_failure_gives_no_buttons(t, monkeypatch):
    pytest.importorskip("pytesseract")

    def boom(*a, **k):
        raise RuntimeError("Tesseract process timeout")
    monkeypatch.setattr(moves, "ocr_available", lambda: True)
    monkeypatch.setattr(moves.pytesseract, "image_to_data", boom)
    screen = frame("move_list.png")
    _, cancel = classify(screen, t)
    assert moves.read_move_buttons(screen, cancel) == []


def test_no_ocr_gives_no_buttons(t, monkeypatch):
    monkeypatch.setattr(moves, "ocr_available", lambda: False)
    screen = frame("move_list.png")
    _, cancel = classify(screen, t)
    assert moves.read_move_buttons(screen, cancel) == []
