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
_EMPTY_PASSES = 2   # give up after this many passes that read no levels at all
MAX_LEVEL = 100
_FIX = str.maketrans({"S": "5", "s": "5", "O": "0", "o": "0", "I": "1", "l": "1"})


BELOW_NORMAL_PRIORITY_CLASS = 0x4000


def _below_normal_tesseract() -> None:
    """Start Tesseract at below-normal priority on Windows so Roblox keeps the CPU first."""
    if pytesseract is None or not hasattr(pytesseract.pytesseract, "subprocess_args"):
        return
    import subprocess
    if not hasattr(subprocess, "STARTUPINFO"):   # not Windows
        return
    original = pytesseract.pytesseract.subprocess_args
    if getattr(original, "_below_normal", False):
        return

    def subprocess_args(*args, **kwargs):
        out = original(*args, **kwargs)
        out["creationflags"] = out.get("creationflags", 0) | BELOW_NORMAL_PRIORITY_CLASS
        return out
    subprocess_args._below_normal = True
    pytesseract.pytesseract.subprocess_args = subprocess_args


_below_normal_tesseract()


def bundled_tesseract() -> str:
    """tesseract.exe shipped inside the app (tesseract/ next to ui/), if any."""
    from .paths import resource
    return str(resource("tesseract/tesseract.exe"))


def _configure() -> bool:
    if pytesseract is None:
        return False
    bundled = bundled_tesseract()
    if os.path.exists(bundled):     # the exe's own copy wins over any install
        pytesseract.pytesseract.tesseract_cmd = bundled
        os.environ["TESSDATA_PREFIX"] = os.path.join(os.path.dirname(bundled), "tessdata")
        return True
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
    for i, (thresh, psm) in enumerate(_PASSES):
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
        elif i + 1 >= _EMPTY_PASSES and not votes:
            # No "Lv" text after the first passes: the panel isn't up. Skipping the rest
            # saves ~4 Tesseract runs every check while battling or walking.
            return []
    if not votes:
        return []
    best = max(votes.items(), key=lambda kv: (kv[1], len(kv[0])))[0]
    return list(best)


_XP_RE = re.compile(r"\+\s*([0-9][0-9,.OoBSsIl]{0,8})\s*[XxK]\s*P")
_XP_FIX = str.maketrans({"S": "5", "s": "5", "O": "0", "o": "0", "I": "1", "l": "1", "B": "8"})
MAX_XP = 1_000_000
# (min green/blue, how much greener than red, psm): the "+N XP" lines are light teal.
_XP_PASSES = ((150, 50, 6), (140, 40, 11), (150, 50, 11))


def parse_xp(text: str) -> List[int]:
    """'+1,045 XP' lines -> [1045, ...] in reading order."""
    out = []
    for m in _XP_RE.finditer(text):
        digits = m.group(1).translate(_XP_FIX).replace(",", "").replace(".", "")
        if digits.isdigit() and 1 <= int(digits) <= MAX_XP:
            out.append(int(digits))
    return out


def read_xp(screen: np.ndarray,
            region_frac: Tuple[float, float, float, float] = (0, 0.2, 0.16, 0.95)) -> List[int]:
    """OCR the '+N XP' lines of the party panel; [] if none are visible or OCR is missing."""
    if not _configure() or screen.ndim != 3:
        return []
    h, w = screen.shape[:2]
    x0, y0, x1, y1 = region_frac
    crop = screen[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
    if crop.size == 0:
        return []
    p = crop.astype(np.int16)
    b, g, r = p[..., 0], p[..., 1], p[..., 2]
    votes = Counter()
    for gmin, dr, psm in _XP_PASSES:
        mask = ((g > gmin) & (b > gmin) & (g - r > dr)).astype(np.uint8) * 255
        if not mask.any():
            return []
        mask = cv2.resize(mask, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        try:
            text = pytesseract.image_to_string(255 - mask, config=f"--psm {psm}",
                                               timeout=OCR_TIMEOUT_S)
        except Exception:
            return []
        xp = tuple(parse_xp(text))
        if xp:
            votes[xp] += 1
    if not votes:
        return []
    return list(max(votes.items(), key=lambda kv: (kv[1], len(kv[0])))[0])


def target_reached(levels: Sequence[int], party_size: int, target: int) -> bool:
    return (len(levels) == party_size
            and all(1 <= lv <= MAX_LEVEL and lv >= target for lv in levels))
