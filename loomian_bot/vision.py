"""Template matching core."""
from dataclasses import dataclass
from typing import Optional, Sequence

import cv2
import numpy as np

SCALES = (1.0, 0.9, 1.1, 0.8, 1.25, 0.7, 1.4, 0.6, 1.6)


@dataclass(frozen=True)
class Match:
    x: int
    y: int
    w: int
    h: int
    score: float
    scale: float

    @property
    def center(self):
        return (self.x + self.w // 2, self.y + self.h // 2)


def _gray(img: np.ndarray) -> np.ndarray:
    if img.ndim == 2:
        return img
    if img.shape[2] == 4:
        return cv2.cvtColor(img, cv2.COLOR_BGRA2GRAY)
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def find_template(
    screen: np.ndarray,
    tmpl: np.ndarray,
    threshold: float = 0.8,
    scales: Sequence[float] = SCALES,
) -> Optional[Match]:
    """Best match of tmpl in screen over scales, or None if below threshold."""
    sg, tg = _gray(screen), _gray(tmpl)
    sh, sw = sg.shape[:2]
    th, tw = tg.shape[:2]
    best: Optional[Match] = None
    for s in scales:
        w, h = max(1, round(tw * s)), max(1, round(th * s))
        if w > sw or h > sh:
            continue
        t = tg if s == 1.0 else cv2.resize(
            tg, (w, h), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
        res = cv2.matchTemplate(sg, t, cv2.TM_CCOEFF_NORMED)
        res = np.nan_to_num(res, nan=0.0, posinf=0.0, neginf=0.0)
        _, score, _, loc = cv2.minMaxLoc(res)
        if best is None or score > best.score:
            best = Match(int(loc[0]), int(loc[1]), w, h, float(score), float(s))
    if best is None or best.score < threshold:
        return None
    return best
