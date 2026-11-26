"""Pick a move on the move list by its name.

The move list is found by its Cancel button (states.classify). The move names are
big white words with a dark outline, laid out around that button, so the bot:

1. OCRs a region around Cancel (white text only) and groups the words into names,
2. picks the name closest to the chosen move (difflib, case-insensitive), and
3. if OCR is missing or finds nothing close, falls back to a picture of the move
   (templates/move_<slug>.png in the user's template folder), and for Mega Punch to the
   bundled mega_punch template.

Returns None when nothing matches: the bot then stops instead of clicking a guess.
"""
import difflib
import re
from pathlib import Path
from typing import List, Optional, Tuple, Union

import cv2
import numpy as np

from .levels import OCR_TIMEOUT_S, ocr_available
from .states import DEFAULT_TEMPLATE_DIR
from .vision import Match, find_template

try:
    import pytesseract
except ImportError:  # pragma: no cover
    pytesseract = None

MIN_RATIO = 0.75
TEMPLATE_THRESHOLD = 0.85
# The move buttons sit around Cancel: up to ~2.6 Cancel-widths left and right of it and
# ~3.5 Cancel-heights above it (measured on the 1920x1008 recording).
REGION_LEFT_W, REGION_RIGHT_W = 1.5, 1.5
REGION_UP_H, REGION_DOWN_H = 3.5, 0.2
WHITE_MIN = 215          # move names are near-white; sub-labels are smaller (filtered by height)
NAME_HEIGHT_FRAC = 0.65  # a word belongs to a name if it is at least this tall vs the tallest
OCR_UPSCALE = 0.6        # OCR at this fraction of full resolution (names are ~45 px tall)


def slug(name: str) -> str:
    """'Mega Punch' -> 'mega_punch' (template file names for each move)."""
    return "_".join(re.findall(r"[a-z0-9]+", name.lower()))


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


def best_move(buttons: List[Tuple[str, Match]], name: str,
              min_ratio: float = MIN_RATIO) -> Optional[Match]:
    """The button whose text is closest to `name`, or None if none is at least min_ratio."""
    want = _norm(name)
    best, best_ratio = None, min_ratio
    for text, match in buttons:
        ratio = difflib.SequenceMatcher(None, _norm(text), want).ratio()
        if ratio >= best_ratio and (best is None or ratio > best_ratio):
            best, best_ratio = match, ratio
    return best


def _region(screen: np.ndarray, cancel: Match) -> Tuple[int, int, int, int]:
    h, w = screen.shape[:2]
    x0 = max(0, int(cancel.x - cancel.w * REGION_LEFT_W))
    x1 = min(w, int(cancel.x + cancel.w * (1 + REGION_RIGHT_W)))
    y0 = max(0, int(cancel.y - cancel.h * REGION_UP_H))
    y1 = min(h, int(cancel.y + cancel.h * (1 + REGION_DOWN_H)))
    return x0, y0, x1, y1


def _group_words(words: List[Tuple[str, int, int, int, int]]) -> List[Tuple[str, Match]]:
    """Join words on the same row that sit close together ('Mega' + 'Punch')."""
    words = sorted(words, key=lambda w: w[1])   # left to right, so names read in order
    lines: List[list] = []
    for text, x, y, ww, hh in words:
        cy = y + hh / 2
        for line in lines:
            lx0, ly0, lx1, ly1 = line[1]
            lh = max(ly1 - ly0, hh)
            gap = max(x, lx0) - min(x + ww, lx1)    # horizontal space between the two boxes
            if abs(cy - (ly0 + ly1) / 2) <= lh * 0.5 and gap <= lh * 1.2:
                line[0].append(text)
                line[1] = (min(lx0, x), min(ly0, y), max(lx1, x + ww), max(ly1, y + hh))
                break
        else:
            lines.append([[text], (x, y, x + ww, y + hh)])
    out = []
    for parts, (x0, y0, x1, y1) in lines:
        out.append((" ".join(parts), Match(x0, y0, x1 - x0, y1 - y0, 1.0, 1.0)))
    return out


def read_move_buttons(screen: np.ndarray, cancel: Match) -> List[Tuple[str, Match]]:
    """OCR the move names around the Cancel button -> [(name, box in screen pixels)].

    Returns [] if Tesseract is missing or fails.
    """
    if not ocr_available():
        return []
    x0, y0, x1, y1 = _region(screen, cancel)
    crop = screen[y0:y1, x0:x1]
    if crop.size == 0 or crop.ndim != 3:
        return []
    # White text: every channel high. Scale so the names are ~25-30 px tall for Tesseract.
    k = OCR_UPSCALE * (1.0 / cancel.scale if cancel.scale else 1.0)
    white = (crop.min(axis=2) >= WHITE_MIN).astype(np.uint8) * 255
    if k != 1.0:
        white = cv2.resize(white, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    img = 255 - white   # black text on white
    try:
        data = pytesseract.image_to_data(img, config="--psm 11",
                                         output_type=pytesseract.Output.DICT,
                                         timeout=OCR_TIMEOUT_S)
    except Exception:
        return []
    words = []
    for i, text in enumerate(data.get("text", [])):
        text = re.sub(r"[^A-Za-z0-9'\- ]", "", str(text)).strip()
        if len(text) < 2 or not any(c.isalpha() for c in text):
            continue
        try:
            conf = float(data["conf"][i])
        except (KeyError, ValueError):
            conf = 0.0
        if conf < 30:
            continue
        x, y = data["left"][i] / k + x0, data["top"][i] / k + y0
        ww, hh = data["width"][i] / k, data["height"][i] / k
        words.append((text, int(x), int(y), int(ww), int(hh)))
    if not words:
        return []
    tallest = max(w[4] for w in words)
    words = [w for w in words if w[4] >= tallest * NAME_HEIGHT_FRAC]
    return _group_words(words)


def _load(path: Path) -> Optional[np.ndarray]:
    if not path.is_file():
        return None
    buf = np.fromfile(str(path), np.uint8)   # copes with non-ASCII Windows paths
    return cv2.imdecode(buf, cv2.IMREAD_COLOR) if buf.size else None


def _template_near(screen: np.ndarray, cancel: Match, tmpl: np.ndarray) -> Optional[Match]:
    x0, y0, x1, y1 = _region(screen, cancel)
    area = screen[y0:y1, x0:x1]
    th, tw = tmpl.shape[:2]
    if area.size == 0:
        return None
    s = cancel.scale or 1.0
    scales = tuple(sorted({round(s + d, 3) for d in (-0.05, -0.025, 0.0, 0.025, 0.05)}))
    if tw * min(scales) > area.shape[1] or th * min(scales) > area.shape[0]:
        return None
    m = find_template(area, tmpl, threshold=TEMPLATE_THRESHOLD, scales=scales)
    if m is None:
        return None
    return Match(m.x + x0, m.y + y0, m.w, m.h, m.score, m.scale)


def find_move(screen: np.ndarray, cancel: Match, name: str,
              templates_dir: Union[str, Path, None] = DEFAULT_TEMPLATE_DIR) -> Optional[Match]:
    """Box of the move button called `name`, or None if it can't be found for sure."""
    if screen.ndim != 3 or screen.shape[0] < 50 or screen.shape[1] < 50:
        return None
    m = best_move(read_move_buttons(screen, cancel), name)
    if m is not None:
        return m
    candidates = []
    if templates_dir is not None:
        candidates.append(Path(templates_dir) / f"move_{slug(name)}.png")
    if slug(name) == "mega_punch":
        if templates_dir is not None:
            candidates.append(Path(templates_dir) / "mega_punch.png")
        candidates.append(DEFAULT_TEMPLATE_DIR / "mega_punch.png")
    for path in candidates:
        tmpl = _load(path)
        if tmpl is not None:
            m = _template_near(screen, cancel, tmpl)
            if m is not None:
                return m
    return None
