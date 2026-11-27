"""Screen capture (mss) and Windows DPI awareness. Importing never needs a display."""
import sys
import threading

import numpy as np


def make_dpi_aware() -> None:
    """Make screen and mouse coordinates physical pixels on Windows; no-op elsewhere.

    Never raises.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor aware
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def lower_thread_priority() -> None:
    """Run the calling thread (the bot loop) below normal priority on Windows, so Roblox and
    the F7/F8 hotkeys always come first. No-op elsewhere; never raises."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        THREAD_PRIORITY_BELOW_NORMAL = -1
        k32 = ctypes.windll.kernel32
        k32.SetThreadPriority(k32.GetCurrentThread(), THREAD_PRIORITY_BELOW_NORMAL)
    except Exception:
        pass


def _default_factory():
    import mss  # lazy: needs a display
    return getattr(mss, "MSS", None) or mss.mss  # mss >= 10.2 deprecates mss.mss


class ScreenGrabber:
    """Grabs one monitor as a BGR ndarray.

    mss handles are thread-bound on Windows, so each thread gets its own instance.
    `offset` is the monitor's (left, top) in virtual-screen coordinates, to be added
    to screenshot coordinates before clicking.
    """

    def __init__(self, monitor: int = 1, factory=None):
        self._factory = factory or _default_factory()
        self._local = threading.local()
        with self._factory() as sct:
            monitors = sct.monitors
            if not 0 <= monitor < len(monitors):
                raise ValueError(f"monitor {monitor} not found (have 1..{len(monitors) - 1})")
            self.monitor = dict(monitors[monitor])

    @property
    def offset(self):
        return int(self.monitor["left"]), int(self.monitor["top"])

    def _sct(self):
        sct = getattr(self._local, "sct", None)
        if sct is None:
            sct = self._local.sct = self._factory()
        return sct

    def grab(self) -> np.ndarray:
        shot = np.asarray(self._sct().grab(self.monitor))  # BGRA
        return np.ascontiguousarray(shot[:, :, :3])
