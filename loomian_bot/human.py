"""Human-like mouse input. Importing this module never needs a display."""
import math
import random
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


class Mouse:
    def __init__(self, human=True, rng=None, offset=(0, 0), backend=None, sleep=time.sleep):
        self.human = human
        self.rng = rng or random.Random()
        self.offset = offset
        self.sleep = sleep
        if backend is None:
            import pyautogui  # lazy: needs a display
            pyautogui.PAUSE = 0  # FAILSAFE intentionally left on
            backend = pyautogui
        self.backend = backend

    def to_screen(self, x, y):
        return int(x) + self.offset[0], int(y) + self.offset[1]

    def click(self, x, y):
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
        b.mouseDown()
        self.sleep(hold)
        b.mouseUp()
