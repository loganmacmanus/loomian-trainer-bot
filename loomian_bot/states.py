"""Screen-state classification for the Loomian Legacy trainer bot.

All shipped templates are stored at the recording's resolution (1920x1008).
Every decision is made on a full-resolution find_template score, so the
thresholds below were measured at full resolution. Lower resolutions are only
used to find *where* and *at what scale* to look:

* Hit path: if the template was found before, search the whole screen at its
  cached scale only (half-res grayscale for large templates, full-res for the
  small text_arrow), then verify at full resolution in a small window there.
* Miss path (no cache, or the cached scale failed): coarse search over
  COARSE_SCALES on a downscaled grayscale screen (quarter-res, half-res for
  text_arrow), keep the best COARSE_TOP_K scales, and verify each at full
  resolution in a window around its location at scale +/- FINE_STEP.

A successful verification stores the scale in the Templates' scale cache.
"""
from dataclasses import dataclass, field, fields
from enum import Enum
from pathlib import Path
from typing import Dict, Optional, Tuple, Union

import cv2
import numpy as np

from .vision import Match, find_template

DEFAULT_TEMPLATE_DIR = Path(__file__).parent / "templates"

TEMPLATE_NAMES = ("reassign_box", "reassign_text", "rematch_text", "switch_no",
                  "evolve_cancel", "text_arrow", "mega_punch", "fight",
                  "battle_hud", "overworld_ui", "mastery_title", "mastery_ok", "move_cancel",
                  "trainer")
# Templates the bot can run without (a missing file loads as None).
OPTIONAL_TEMPLATES = ("trainer",)

# Measured over the whole recording at 2 fps (see task-2 report).
THRESHOLDS = {
    "reassign_box": 0.85,   # true >= 0.94, false <= 0.55
    "reassign_text": 0.80,
    "rematch_text": 0.80,
    "switch_no": 0.85,
    "evolve_cancel": 0.85,  # false <= 0.70
    "text_arrow": 0.80,     # gray false <= 0.84, so also needs the red check below
    "mega_punch": 0.85,     # false <= 0.77 (half-slid-in move list)
    "fight": 0.80,          # false <= 0.48
    "battle_hud": 0.85,     # false <= 0.69
    "mastery_title": 0.80,  # 'Mastery Progress' heading: false <= 0.47 over the recording
    "mastery_ok": 0.85,     # its OK button (searched anywhere): false <= 0.68
    "move_cancel": 0.85,    # move list's Cancel button: true 1.00, false <= 0.65 over test frames
    "overworld_ui": 0.75,   # 'All Discs' button: true 1.00, false <= 0.42 over the recording
    "trainer": 0.85,        # false <= 0.72
}

COARSE_SCALES = tuple(round(0.5 + 0.05 * i, 2) for i in range(25))  # 0.5 .. 1.7
COARSE_TOP_K = 3
FINE_STEP = 0.025
# Templates whose coarse/hit search runs at half instead of quarter resolution,
# and whose hit path runs at full resolution (too small to localise when shrunk).
SMALL = ("text_arrow",)


def _red_on_white(patch: np.ndarray) -> bool:
    """The text arrow is a red triangle (~23% of its template) on white (~70%)."""
    p = patch.astype(np.int16)
    b, g, r = p[..., 0], p[..., 1], p[..., 2]
    red = ((r > 150) & (r - g > 70) & (r - b > 50)).mean()
    white = (p.min(axis=2) > 200).mean()
    return 0.10 <= red <= 0.40 and white >= 0.45


# Extra colour checks: find_template is grayscale-only.
COLOR_CHECKS = {"text_arrow": _red_on_white}


class State(Enum):
    REASSIGN = "reassign"
    SWITCH_PROMPT = "switch_prompt"
    REMATCH = "rematch"
    MASTERY = "mastery"
    EVOLVING = "evolving"
    TEXT = "text"
    MOVE_LIST = "move_list"
    BATTLE_MENU = "battle_menu"
    IN_BATTLE = "in_battle"
    OVERWORLD = "overworld"
    UNKNOWN = "unknown"


def _gray(img: np.ndarray) -> np.ndarray:
    return img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def _shrink(img: np.ndarray, f: float) -> np.ndarray:
    return cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)


@dataclass(frozen=True)
class Templates:
    reassign_box: np.ndarray
    reassign_text: np.ndarray
    rematch_text: np.ndarray
    switch_no: np.ndarray
    evolve_cancel: np.ndarray
    text_arrow: np.ndarray
    mega_punch: np.ndarray
    fight: np.ndarray
    battle_hud: np.ndarray
    overworld_ui: np.ndarray
    mastery_title: np.ndarray
    mastery_ok: np.ndarray
    move_cancel: np.ndarray
    trainer: Optional[np.ndarray] = None
    # name -> last scale at which the template was verified (mutable cache)
    scale_cache: Dict[str, float] = field(default_factory=dict, compare=False, repr=False)
    _pyr: Dict[str, Tuple[np.ndarray, np.ndarray, np.ndarray]] = field(
        default_factory=dict, compare=False, repr=False)

    @classmethod
    def load(cls, directory: Union[str, Path] = DEFAULT_TEMPLATE_DIR) -> "Templates":
        directory = Path(directory)
        images = {}
        for name in TEMPLATE_NAMES:
            path = directory / f"{name}.png"
            if not path.is_file():
                if name in OPTIONAL_TEMPLATES:
                    images[name] = None
                    continue
                raise FileNotFoundError(f"template missing: {path}")
            # imdecode(np.fromfile) instead of imread: imread fails on non-ASCII Windows paths
            buf = np.fromfile(str(path), np.uint8)
            img = cv2.imdecode(buf, cv2.IMREAD_COLOR) if buf.size else None
            if img is None:
                if name in OPTIONAL_TEMPLATES:
                    images[name] = None
                    continue
                raise ValueError(f"template unreadable: {path}")
            images[name] = img
        return cls(**images)

    def pyramid(self, name: str) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(full, half, quarter) grayscale versions of a template, cached."""
        if name not in self._pyr:
            g = _gray(getattr(self, name))
            self._pyr[name] = (g, _shrink(g, 0.5), _shrink(g, 0.25))
        return self._pyr[name]


class _Screen:
    """Grayscale screen at full, half and quarter resolution."""

    def __init__(self, screen: np.ndarray):
        self.bgr = screen if screen.ndim == 3 else None
        self.full = _gray(screen)
        self.half = _shrink(self.full, 0.5)
        self.quarter = _shrink(self.full, 0.25)

    def level(self, f: float) -> np.ndarray:
        return {1.0: self.full, 0.5: self.half, 0.25: self.quarter}[f]


def _verify(scr: _Screen, tmpl: np.ndarray, x: float, y: float, scales,
            threshold: float) -> Optional[Match]:
    """Full-resolution find_template in a window around (x, y) (full-res coords)."""
    smax = max(scales)
    th, tw = tmpl.shape[:2]
    w, h = int(tw * smax) + 1, int(th * smax) + 1
    pad = int(max(w, h) * 0.15) + 8
    H, W = scr.full.shape[:2]
    x0, y0 = max(0, int(x) - pad), max(0, int(y) - pad)
    x1, y1 = min(W, int(x) + w + pad), min(H, int(y) + h + pad)
    m = find_template(scr.full[y0:y1, x0:x1], tmpl, threshold=threshold, scales=scales)
    if m is None:
        return None
    return Match(m.x + x0, m.y + y0, m.w, m.h, m.score, m.scale)


def _fine(s: float):
    return tuple(sorted({round(s + d, 3) for d in (-FINE_STEP, 0.0, FINE_STEP)}))


def _color_ok(scr: _Screen, name: str, m: Optional[Match]) -> bool:
    check = COLOR_CHECKS.get(name)
    if m is None or check is None:
        return m is not None
    if scr.bgr is None:
        return False
    return check(scr.bgr[m.y:m.y + m.h, m.x:m.x + m.w])


def _find(scr: _Screen, t: Templates, name: str) -> Optional[Match]:
    if getattr(t, name) is None:  # optional template not provided
        return None
    full, half, quarter = t.pyramid(name)
    threshold = THRESHOLDS[name]
    small = name in SMALL

    cached = t.scale_cache.get(name)
    if cached is not None:
        if small:
            m = find_template(scr.full, full, threshold=threshold, scales=(cached,))
        else:
            c = find_template(scr.half, half, threshold=-1.0, scales=(cached,))
            m = c and _verify(scr, full, c.x * 2, c.y * 2, (cached,), threshold)
        if _color_ok(scr, name, m):
            return m

    f = 0.5 if small else 0.25
    shot, tm = scr.level(f), (half if small else quarter)
    coarse = []
    for s in COARSE_SCALES:
        c = find_template(shot, tm, threshold=-1.0, scales=(s,))
        if c is not None:
            coarse.append(c)
    coarse.sort(key=lambda c: c.score, reverse=True)
    best = None
    for c in coarse[:COARSE_TOP_K]:
        m = _verify(scr, full, c.x / f, c.y / f, _fine(c.scale), threshold)
        if _color_ok(scr, name, m) and (best is None or m.score > best.score):
            best = m
    if best is not None:
        t.scale_cache[name] = best.scale
    return best


def _part(box: Match, top: float, bottom: float) -> Match:
    """Horizontal band of a box, from fraction `top` to `bottom` of its height."""
    y0, y1 = box.y + int(box.h * top), box.y + int(box.h * bottom)
    return Match(box.x, y0, box.w, y1 - y0, box.score, box.scale)


def _no(box: Match) -> Match:
    return _part(box, 0.55, 0.88)      # band centred on the "No" glyph of a Yes/No box


def _yes(box: Match) -> Match:
    return _part(box, 1 / 6, 1 / 2)    # "Yes" row of a Yes/No box


# After the Yes/No prompts, the first detected template decides the state.
_ORDER = (
    (State.EVOLVING, "evolve_cancel"),
    (State.TEXT, "text_arrow"),
    (State.MOVE_LIST, "move_cancel"),
    (State.BATTLE_MENU, "fight"),
    (State.IN_BATTLE, "battle_hud"),
    (State.OVERWORLD, "overworld_ui"),
)


def classify(screen: np.ndarray, t: Templates) -> Tuple[State, Optional[Match]]:
    """Return the current screen state and the Match to click (or the detecting match).

    Priority: REASSIGN, SWITCH_PROMPT, REMATCH, MASTERY, EVOLVING, TEXT, MOVE_LIST,
    BATTLE_MENU, IN_BATTLE, OVERWORLD, UNKNOWN.

    REASSIGN -> "No" of the white Yes/No box (question "reassign its moves");
    SWITCH_PROMPT -> "No" of the blue Yes/No box; REMATCH -> "Yes" of the white
    box (question "Wanna see my cool Loomians"); a white box with any other
    question -> (UNKNOWN, None). MASTERY ('Mastery Progress' panel) -> its OK button,
    wherever it is (None until it is visible). TEXT -> red triangle; MOVE_LIST -> the list's Cancel button (detecting match:
    the bot picks the move button itself, see moves.find_move);
    BATTLE_MENU -> Fight; OVERWORLD (seen from the 'All Discs' button) -> the trainer
    if the optional trainer picture matches, else None (the bot then uses the saved
    trainer spot); IN_BATTLE -> HUD nameplate
    (detecting match, not to be clicked); EVOLVING -> None (the Cancel button
    is never handed to the click layer).
    """
    scr = _Screen(screen)
    box = _find(scr, t, "reassign_box")
    if box is not None and _find(scr, t, "reassign_text") is not None:
        return State.REASSIGN, _no(box)
    switch = _find(scr, t, "switch_no")
    if switch is not None:
        return State.SWITCH_PROMPT, _no(switch)
    if box is not None:
        if _find(scr, t, "rematch_text") is not None:
            return State.REMATCH, _yes(box)
        return State.UNKNOWN, None
    if _find(scr, t, "mastery_title") is not None:
        # The OK button moves with the panel's size, so it is searched for anywhere.
        return State.MASTERY, _find(scr, t, "mastery_ok")
    for state, name in _ORDER:
        m = _find(scr, t, name)
        if m is not None:
            if state is State.EVOLVING:
                return state, None
            if state is State.OVERWORLD:
                return state, _find(scr, t, "trainer")
            return state, m
    return State.UNKNOWN, None
