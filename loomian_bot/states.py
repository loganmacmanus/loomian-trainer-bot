"""Screen-state classification for the Loomian Legacy trainer bot.

All shipped templates are cut at the recording's resolution (1920x1008).
Matching is coarse-to-fine so that any UI scale between 0.5x and 1.7x is
found at full resolution:

1. coarse: screen and template at half size, every scale in COARSE_SCALES;
2. fine: full-resolution find_template on the best COARSE_TOP_K coarse scales
   +/- FINE_STEP. The per-template threshold is applied to the fine score.
"""
from dataclasses import dataclass, fields
from enum import Enum
from pathlib import Path
from typing import Optional, Tuple, Union

import cv2
import numpy as np

from .vision import Match, find_template

DEFAULT_TEMPLATE_DIR = Path(__file__).parent / "templates"

TEMPLATE_NAMES = ("reassign_box", "evolve_cancel", "text_arrow",
                  "mega_punch", "fight", "battle_hud", "trainer")

# Chosen from a 2 fps scan of the whole recording (see task-2 report):
# true matches score >= 0.94; worst false matches are listed beside each.
THRESHOLDS = {
    "reassign_box": 0.85,   # false <= 0.55
    "evolve_cancel": 0.85,  # false <= 0.70
    "text_arrow": 0.95,     # false <= 0.84 (small shape: keep high)
    "mega_punch": 0.85,     # false <= 0.77 (half-slid-in move list)
    "fight": 0.80,          # false <= 0.48
    "battle_hud": 0.85,     # false <= 0.69
    "trainer": 0.85,        # false <= 0.72
}

COARSE_SCALES = tuple(round(0.5 + 0.05 * i, 2) for i in range(25))  # 0.5 .. 1.7
COARSE_TOP_K = 2
FINE_STEP = 0.025


class State(Enum):
    REASSIGN = "reassign"
    EVOLVING = "evolving"
    TEXT = "text"
    MOVE_LIST = "move_list"
    BATTLE_MENU = "battle_menu"
    IN_BATTLE = "in_battle"
    OVERWORLD = "overworld"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Templates:
    reassign_box: np.ndarray
    evolve_cancel: np.ndarray
    text_arrow: np.ndarray
    mega_punch: np.ndarray
    fight: np.ndarray
    battle_hud: np.ndarray
    trainer: np.ndarray

    @classmethod
    def load(cls, directory: Union[str, Path] = DEFAULT_TEMPLATE_DIR) -> "Templates":
        directory = Path(directory)
        images = {}
        for f in fields(cls):
            path = directory / f"{f.name}.png"
            if not path.is_file():
                raise FileNotFoundError(f"template missing: {path}")
            img = cv2.imread(str(path), cv2.IMREAD_COLOR)
            if img is None:
                raise ValueError(f"template unreadable: {path}")
            images[f.name] = img
        return cls(**images)


def _half(img: np.ndarray) -> np.ndarray:
    return cv2.resize(img, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)


def _match(screen: np.ndarray, screen_half: np.ndarray,
           tmpl: np.ndarray, threshold: float) -> Optional[Match]:
    tmpl_half = _half(tmpl)
    coarse = []
    for s in COARSE_SCALES:
        m = find_template(screen_half, tmpl_half, threshold=-1.0, scales=(s,))
        if m is not None:
            coarse.append((m.score, s))
    if not coarse:
        return None
    coarse.sort(reverse=True)
    fine = sorted({round(s + d, 3) for _, s in coarse[:COARSE_TOP_K]
                   for d in (-FINE_STEP, 0.0, FINE_STEP)})
    return find_template(screen, tmpl, threshold=threshold, scales=fine)


def _no_button(box: Match) -> Match:
    """Lower third of the Yes/No box, where "No" is."""
    top = box.h * 2 // 3
    return Match(box.x, box.y + top, box.w, box.h - top, box.score, box.scale)


# Priority order: first detected template decides the state.
_ORDER = (
    (State.REASSIGN, "reassign_box"),
    (State.EVOLVING, "evolve_cancel"),
    (State.TEXT, "text_arrow"),
    (State.MOVE_LIST, "mega_punch"),
    (State.BATTLE_MENU, "fight"),
    (State.IN_BATTLE, "battle_hud"),
    (State.OVERWORLD, "trainer"),
)


def classify(screen: np.ndarray, t: Templates) -> Tuple[State, Optional[Match]]:
    """Return the current screen state and the Match to click (or the detecting match).

    REASSIGN -> Match over the "No" (lower third of the box); TEXT -> red triangle;
    MOVE_LIST -> Mega Punch; BATTLE_MENU -> Fight; OVERWORLD -> trainer;
    EVOLVING -> Cancel button (detecting match, not to be clicked);
    IN_BATTLE -> HUD nameplate; UNKNOWN -> None.
    """
    screen_half = _half(screen)
    for state, name in _ORDER:
        m = _match(screen, screen_half, getattr(t, name), THRESHOLDS[name])
        if m is not None:
            return state, (_no_button(m) if state is State.REASSIGN else m)
    return State.UNKNOWN, None
