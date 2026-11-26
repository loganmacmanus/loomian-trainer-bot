"""Human-like mouse input. Importing this module never needs a display."""
import math
import random
import sys
import time


def bezier_path(start, end, rng, steps=None):
    """Cubic Bezier from start to end with random control points; ease in/out."""
    (x0, y0), (x3, y3) = start, end
    dist = math.hypot(x3 - x0, y3 - y0)
    if steps is None:
        steps = max(12, min(40, int(dist / 20) + 10))
    spread = max(5.0, dist * 0.25)

    def ctrl(t):
        return (x0 + (x3 - x0) * t + rng.uniform(-spread, spread),
                y0 + (y3 - y0) * t + rng.uniform(-spread, spread))

    x1, y1 = ctrl(0.3)
    x2, y2 = ctrl(0.7)
    pts = []
    for i in range(steps + 1):
        u = i / steps
        t = u * u * (3 - 2 * u)  # smoothstep easing
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3
        pts.append((round(a * x0 + b * x1 + c * x2 + d * x3),
                    round(a * y0 + b * y1 + c * y2 + d * y3)))
    pts[0] = (int(x0), int(y0))
    pts[-1] = (int(x3), int(y3))
    return pts


def jitter_point(match, rng, margin=0.25):
    """Random point inside the central region of the match box (margin per side)."""
    x = match.x + match.w * rng.uniform(margin, 1 - margin)
    y = match.y + match.h * rng.uniform(margin, 1 - margin)
    return int(round(x)), int(round(y))


def human_delay(rng, base=0.35):
    """Right-skewed random delay in seconds, clamped to [0.15, 3.0]."""
    return min(3.0, max(0.15, base * rng.lognormvariate(0, 0.5)))


MOUSEEVENTF_MOVE = 0x0001


class PyAutoGuiBackend:
    """pyautogui plus nudge(): a 1-pixel relative wiggle.

    pyautogui moves with SetCursorPos, which sends no relative movement; Roblox can
    ignore clicks that are not preceded by one, so nudge() sends a real relative move.
    """

    def __init__(self, pg):
        self.pg = pg

    def position(self):
        return self.pg.position()

    def moveTo(self, x, y):
        self.pg.moveTo(x, y)

    def mouseDown(self):
        self.pg.mouseDown()

    def mouseUp(self):
        self.pg.mouseUp()

    def press(self, name):
        self.pg.press(name)

    def nudge(self):
        if sys.platform != "win32":
            return
        import ctypes
        user32 = ctypes.windll.user32
        user32.mouse_event(MOUSEEVENTF_MOVE, 1, 0, 0, 0)
        user32.mouse_event(MOUSEEVENTF_MOVE, -1, 0, 0, 0)


class Mouse:
    def __init__(self, human=True, rng=None, offset=(0, 0), backend=None, sleep=time.sleep,
                 should_stop=lambda: False):
        self.human = human
        self.rng = rng or random.Random()
        self.offset = offset
        self.sleep = sleep
        self.should_stop = should_stop
        if backend is None:
            import pyautogui  # lazy: needs a display
            pyautogui.PAUSE = 0  # FAILSAFE intentionally left on
            backend = PyAutoGuiBackend(pyautogui)
        self.backend = backend

    def to_screen(self, x, y):
        return int(x) + self.offset[0], int(y) + self.offset[1]

    def click(self, x, y) -> bool:
        """Move to (x, y) and click. Returns False if a stop aborted it before the press."""
        sx, sy = self.to_screen(x, y)
        b = self.backend
        if self.human:
            cur = tuple(b.position())
            path = bezier_path(cur, (sx, sy), self.rng)
            per_step = self.rng.uniform(0.15, 0.6) / len(path)
            for px, py in path:
                b.moveTo(px, py)
                self.sleep(per_step)
            hold = self.rng.uniform(0.06, 0.14)
        else:
            b.moveTo(sx, sy)
            hold = 0.04
        b.nudge()
        if self.should_stop():
            return False
        b.mouseDown()
        try:
            self.sleep(hold)
        finally:
            b.mouseUp()
        return True

    def key(self, name: str) -> bool:
        """Press and release one key (e.g. 'esc'). False if a stop came first."""
        if self.should_stop():
            return False
        if self.human:
            self.sleep(self.rng.uniform(0.05, 0.2))
        self.backend.press(name)
        return True
