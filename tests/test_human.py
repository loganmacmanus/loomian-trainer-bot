import random

from loomian_bot.human import Mouse, bezier_path, human_delay, jitter_point
from loomian_bot.vision import Match


class FakeBackend:
    def __init__(self, pos=(5, 7)):
        self.pos = pos
        self.calls = []

    def moveTo(self, x, y, duration=0):
        self.pos = (x, y)
        self.calls.append(("move", x, y))

    def mouseDown(self):
        self.calls.append(("down",))

    def mouseUp(self):
        self.calls.append(("up",))

    def position(self):
        return self.pos


def test_bezier_path_endpoints_and_length():
    for seed in range(50):
        rng = random.Random(seed)
        path = bezier_path((10, 20), (400, 300), rng)
        assert path[0] == (10, 20)
        assert path[-1] == (400, 300)
        assert len(path) >= 10


def test_bezier_path_same_point():
    path = bezier_path((50, 50), (50, 50), random.Random(1))
    assert path[0] == (50, 50) and path[-1] == (50, 50)
    assert len(path) >= 10


def test_jitter_inside_middle_half():
    m = Match(x=100, y=200, w=80, h=40, score=0.9, scale=1.0)
    for seed in range(1000):
        x, y = jitter_point(m, random.Random(seed))
        assert 100 + 0.25 * 80 <= x <= 100 + 0.75 * 80
        assert 200 + 0.25 * 40 <= y <= 200 + 0.75 * 40


def test_human_delay_range_and_variety():
    rng = random.Random(0)
    vals = [human_delay(rng) for _ in range(1000)]
    assert all(0.15 <= v <= 3.0 for v in vals)
    assert len(set(vals)) > 1


def test_to_screen_adds_offset():
    m = Mouse(offset=(1920, 30), backend=FakeBackend(), sleep=lambda s: None)
    assert m.to_screen(10, 20) == (1930, 50)


def test_human_click_ends_at_target():
    b = FakeBackend()
    sleeps = []
    m = Mouse(human=True, rng=random.Random(3), offset=(100, 50), backend=b, sleep=sleeps.append)
    m.click(200, 300)
    assert b.pos == (300, 350)
    assert b.calls[-3] == ("move", 300, 350)
    assert [c for c in b.calls if c[0] == "down"] == [("down",)]
    assert [c for c in b.calls if c[0] == "up"] == [("up",)]
    assert b.calls.index(("down",)) < b.calls.index(("up",))
    assert 0.15 <= sum(sleeps) <= 0.9
    assert 0.06 <= sleeps[-1] <= 0.14  # hold


def test_fast_click():
    b = FakeBackend()
    sleeps = []
    m = Mouse(human=False, offset=(10, 10), backend=b, sleep=sleeps.append)
    m.click(5, 5)
    assert b.calls == [("move", 15, 15), ("down",), ("up",)]
    assert sleeps == [0.04]
