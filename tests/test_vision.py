import cv2
import numpy as np

from loomian_bot.vision import SCALES, Match, find_template


def _screen():
    rng = np.random.default_rng(0)
    img = rng.integers(0, 40, (300, 400, 3), dtype=np.uint8)
    cv2.rectangle(img, (120, 80), (180, 130), (0, 200, 255), -1)
    cv2.circle(img, (150, 105), 12, (255, 0, 0), -1)
    cv2.line(img, (125, 85), (175, 125), (0, 255, 0), 3)
    return img


def test_scales_constant():
    assert SCALES == (1.0, 0.9, 1.1, 0.8, 1.25, 0.7, 1.4, 0.6, 1.6)


def test_match_center():
    assert Match(10, 20, 11, 7, 0.9, 1.0).center == (15, 23)


def test_finds_exact_spot():
    screen = _screen()
    tmpl = screen[70:140, 110:190].copy()
    m = find_template(screen, tmpl)
    assert m is not None
    assert (m.x, m.y) == (110, 70)
    assert m.score > 0.95


def test_finds_in_resized_screen():
    screen = _screen()
    tmpl = screen[70:140, 110:190].copy()
    big = cv2.resize(screen, None, fx=1.25, fy=1.25, interpolation=cv2.INTER_LINEAR)
    m = find_template(big, tmpl)
    assert m is not None
    ex, ey = (110 + 40) * 1.25, (70 + 35) * 1.25
    assert abs(m.center[0] - ex) <= 4 and abs(m.center[1] - ey) <= 4


def test_blank_returns_none():
    tmpl = _screen()[70:140, 110:190].copy()
    assert find_template(np.zeros((300, 400, 3), np.uint8), tmpl) is None


def test_template_larger_than_screen_returns_none():
    tmpl = np.zeros((50, 50, 3), np.uint8)
    assert find_template(np.zeros((20, 20, 3), np.uint8), tmpl) is None
