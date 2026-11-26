"""Watchdog: notices a frozen screen, a closed Roblox window or a disconnect message.

Bot calls check() on every frame it grabs. A returned reason makes the bot stop with
"watchdog: <reason>" (and the app saves a screenshot and sends a Discord alert).
"""
import sys
from typing import Callable, Optional

import cv2
import numpy as np

FREEZE_S = 90.0
FREEZE_DIFF = 1.0          # mean abs gray difference (0-255) on a 64x36 thumbnail
WINDOW_EVERY_S = 5.0
WINDOW_MISSES = 2          # the window must be missing on this many checks in a row
DISCONNECT_EVERY_S = 10.0
DISCONNECT_WORDS = ("disconnected", "error code", "lost connection")
ROBLOX_TITLE = "Roblox"


def roblox_window_open() -> bool:
    """True if a visible top-level window is titled exactly 'Roblox' (always True off Windows)."""
    if sys.platform != "win32":
        return True
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        found = []
        proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def cb(hwnd, _):
            if user32.IsWindowVisible(hwnd):
                n = user32.GetWindowTextLengthW(hwnd)
                if n == len(ROBLOX_TITLE):
                    buf = ctypes.create_unicode_buffer(n + 1)
                    user32.GetWindowTextW(hwnd, buf, n + 1)
                    if buf.value == ROBLOX_TITLE:
                        found.append(hwnd)
                        return False
            return True
        user32.EnumWindows(proto(cb), 0)
        return bool(found)
    except Exception:
        return True   # can't tell: never stop the bot on a failed check


def center_text(screen: np.ndarray) -> str:
    """OCR of the middle of the screen, where Roblox shows its disconnect dialog."""
    from .levels import OCR_TIMEOUT_S, _configure
    if not _configure():
        return ""
    import pytesseract
    h, w = screen.shape[:2]
    crop = screen[int(h * 0.3):int(h * 0.7), int(w * 0.25):int(w * 0.75)]
    if crop.size == 0:
        return ""
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    try:
        return pytesseract.image_to_string(gray, config="--psm 6", timeout=OCR_TIMEOUT_S)
    except Exception:
        return ""


def _thumb(screen: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(screen, cv2.COLOR_BGR2GRAY) if screen.ndim == 3 else screen
    return cv2.resize(gray, (64, 36), interpolation=cv2.INTER_AREA).astype(np.float32)


class Watchdog:
    def __init__(self, freeze_s: float = FREEZE_S,
                 window_check: Optional[Callable[[], bool]] = None,
                 ocr_text: Optional[Callable[[np.ndarray], str]] = None):
        self.freeze_s = freeze_s
        self.window_check = window_check if window_check is not None else roblox_window_open
        self.ocr_text = ocr_text if ocr_text is not None else center_text
        self.reset()

    def reset(self) -> None:
        """Forget timers (after a pause, or at start)."""
        self._ref = None
        self._since: Optional[float] = None
        self._last_window: Optional[float] = None
        self._window_misses = 0
        self._last_ocr: Optional[float] = None

    def check(self, screen: np.ndarray, now: float, paused: bool = False,
              unknown: bool = False) -> Optional[str]:
        """A reason to stop, or None. `unknown`: the bot didn't recognise this screen."""
        if paused:
            self.reset()
            return None
        reason = self._freeze(screen, now)
        if reason:
            return reason
        if self._last_window is None or now - self._last_window >= WINDOW_EVERY_S:
            self._last_window = now
            ok = True
            try:
                ok = bool(self.window_check())
            except Exception:
                ok = True
            self._window_misses = 0 if ok else self._window_misses + 1
            if self._window_misses >= WINDOW_MISSES:
                return "the Roblox window is gone"
        if unknown and (self._last_ocr is None or now - self._last_ocr >= DISCONNECT_EVERY_S):
            self._last_ocr = now
            try:
                text = (self.ocr_text(screen) or "").lower()
            except Exception:
                text = ""
            for word in DISCONNECT_WORDS:
                if word in text:
                    return f"Roblox shows a disconnect message ('{word}')"
        return None

    def _freeze(self, screen: np.ndarray, now: float) -> Optional[str]:
        if screen is None or screen.size == 0:
            return None
        small = _thumb(screen)
        if self._ref is None or self._ref.shape != small.shape:
            self._ref, self._since = small, now
            return None
        if float(np.mean(np.abs(small - self._ref))) >= FREEZE_DIFF:
            self._ref, self._since = small, now
            return None
        if now - self._since >= self.freeze_s:
            return f"the screen hasn't changed for {self.freeze_s:g} s (game frozen?)"
        return None
