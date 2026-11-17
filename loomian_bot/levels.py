"""Party level reading from the post-faint XP panel (OCR)."""
import os
import re
import shutil
from collections import Counter
from typing import List, Sequence, Tuple

import cv2
import numpy as np

try:
    import pytesseract
except ImportError:  # pragma: no cover
    pytesseract = None

_WIN_TESSERACT = (r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                  r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe")
OCR_TIMEOUT_S = 5
_LV_RE = re.compile(r"L[vV]l?\s*([0-9OoSs][0-9OoSsIl]{0,2})")
_PASSES = ((170, 6), (170, 11), (160, 6), (150, 11), (165, 11), (140, 11))
_EARLY_VOTES = 3
MAX_LEVEL = 100
_FIX = str.maketrans({"S": "5", "s": "5", "O": "0", "o": "0", "I": "1", "l": "1"})


def _configure() -> bool:
    if pytesseract is None:
        return False
    if shutil.which("tesseract") is not None:
        return True
    for path in _tesseract_candidates():
        if os.path.exists(path):
            pytesseract.pytesseract.tesseract_cmd = path
            return True
    return False


def _tesseract_candidates() -> List[str]:
    paths = list(_WIN_TESSERACT)
    local = os.environ.get("LOCALAPPDATA")
    if local:  # per-user install
        paths.append(os.path.join(local, "Programs", "Tesseract-OCR", "tesseract.exe"))
    return paths


def ocr_available() -> bool:
    return _configure()


def parse_levels(text: str) -> List[int]:
    out = []
    for m in _LV_RE.finditer(text):
        digits = m.group(1).translate(_FIX)
        if digits.isdigit() and 1 <= int(digits) <= MAX_LEVEL:
            out.append(int(digits))
    return out


def read_levels(screen: np.ndarray,
                region_frac: Tuple[float, float, float, float] = (0, 0.2, 0.16, 0.95)) -> List[int]:
    """OCR the party panel; returns levels top to bottom, or [] if OCR is unavailable."""
    if not _configure():
        return []
    h, w = screen.shape[:2]
    x0, y0, x1, y1 = region_frac
    crop = screen[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
    if crop.size == 0:
        return []
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    gray = cv2.resize(gray, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    # The panel text is semi-transparent near-white (~185/255) over varied scenery, and a single
    # threshold/psm is fragile, so run several passes and take the most common reading.
    votes = Counter()
    for thresh, psm in _PASSES:
        _, bw = cv2.threshold(gray, thresh, 255, cv2.THRESH_BINARY)
        try:
            text = pytesseract.image_to_string(255 - bw, config=f"--psm {psm}",
                                               timeout=OCR_TIMEOUT_S)
        except Exception:  # includes the timeout (RuntimeError): no reading
            return []
        levels = tuple(parse_levels(text))
        if levels:
            votes[levels] += 1
            if votes[levels] >= _EARLY_VOTES:
                break
    if not votes:
        return []
    best = max(votes.items(), key=lambda kv: (kv[1], len(kv[0])))[0]
    return list(best)


def target_reached(levels: Sequence[int], party_size: int, target: int) -> bool:
    return (len(levels) == party_size
            and all(1 <= lv <= MAX_LEVEL and lv >= target for lv in levels))
