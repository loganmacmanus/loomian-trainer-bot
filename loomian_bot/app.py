"""Window-independent app logic: settings, template folder, building the Bot.

Used by api.py; kept free of any window code so it can be tested without a display.
"""
import json
import re
import shutil
from dataclasses import asdict
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple, Union

import cv2
import numpy as np

from .bot import Bot
from .config import Config
from .states import DEFAULT_TEMPLATE_DIR, TEMPLATE_NAMES, Templates, _find, _Screen

MOVE_TEMPLATE_RE = re.compile(r"^move_[a-z0-9_]{1,40}$")   # move_<slug>.png fallbacks
SETTINGS_FILE = "settings.json"
TEMPLATES_DIR = "templates"
DEFAULT_MONITOR = 1
MIN_CROP_PX = 6

OCR_MISSING = ("Tesseract not found - the bot will keep battling but cannot stop at "
               "level 55 by itself; install from https://github.com/UB-Mannheim/tesseract/wiki")

OCR_MISSING_CONFIRM = ("Tesseract not found \u2014 the bot can't stop at level 55 by itself. "
                       "Start anyway?")
CLOSE_JOIN_S = 1.5   # how long closing the window waits for the bot thread to finish

# What to drag a box around for each template (shown in the window and README).
TEMPLATE_HINTS = {
    "reassign_box": "the whole white Yes/No box on the 'reassign its moves?' prompt",
    "reassign_text": "the words 'reassign its moves' in that prompt",
    "rematch_text": "the words 'Wanna see my cool Loomians' in the trainer's rematch question",
    "switch_no": "the whole blue Yes/No box on the 'Will you switch Loomians?' prompt",
    "evolve_cancel": "the blue Cancel button bottom-right during an evolution",
    "text_arrow": "the small red triangle in a text box, plus a little white around it",
    "mega_punch": "the 'Mega Punch' move button (top right of the move list)",
    "move_cancel": "the grey Cancel button at the bottom of the move list (just the word)",
    "fight": "the Fight button in the battle menu (icon + label)",
    "battle_hud": "your lead's nameplate in battle (e.g. 'Ragoon  LV55')",
    "mastery_title": "the words 'Mastery Progress' at the top of the mastery panel",
    "mastery_ok": "the OK button on the mastery panel (just the button)",
    "overworld_ui": "the 'All Discs' button at the bottom of the screen (just the button)",
    "trainer": "optional - the trainer's head and body only, no background (prefer 'Set trainer spot')",
}


# --- settings ----------------------------------------------------------------------

def load_settings(path: Union[str, Path],
                  warn: Callable[[str], None] = print) -> Tuple[Config, int]:
    """Read settings.json -> (Config, monitor). Missing or broken file gives defaults."""
    path = Path(path)
    try:
        config = Config.load(path)
    except Exception as e:
        warn(f"settings file {path.name} is unreadable ({e}); using defaults")
        return Config(), DEFAULT_MONITOR
    monitor = DEFAULT_MONITOR
    if path.is_file():
        try:
            m = json.loads(path.read_text(encoding="utf-8")).get("monitor", DEFAULT_MONITOR)
            monitor = int(m) if int(m) >= 1 else DEFAULT_MONITOR
        except Exception:
            monitor = DEFAULT_MONITOR
    return config, monitor


def save_settings(path: Union[str, Path], config: Config, monitor: int,
                  extras: Optional[dict] = None) -> None:
    """Write settings.json. `extras` holds app-only settings (Discord webhook, ...)."""
    data = dict(extras or {})
    data.update(asdict(config))
    data["break_len_min"] = list(config.break_len_min)
    if config.trainer_spot is not None:
        data["trainer_spot"] = list(config.trainer_spot)
    data["monitor"] = int(monitor)
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(path)   # never leave a half-written settings file


EXTRAS = {"webhook_url": "", "alert_screenshot": False}


def load_extras(path: Union[str, Path]) -> dict:
    """App-only settings from settings.json, with defaults for anything missing or bad."""
    out = dict(EXTRAS)
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return out
    if isinstance(data.get("webhook_url"), str):
        out["webhook_url"] = data["webhook_url"].strip()
    if isinstance(data.get("alert_screenshot"), bool):
        out["alert_screenshot"] = data["alert_screenshot"]
    return out


def _number(text, name: str, kind=float, lo=None, hi=None):
    try:
        value = kind(str(text).strip())
    except ValueError:
        raise ValueError(f"{name} must be a {'whole ' if kind is int else ''}number")
    if lo is not None and value < lo or hi is not None and value > hi:
        raise ValueError(f"{name} must be between {lo} and {hi}")
    return value


def parse_monitor(text) -> int:
    return _number(text, "Monitor", int, 1, 16)


# --- template folder ---------------------------------------------------------------

def ensure_templates(base_dir: Union[str, Path],
                     shipped: Union[str, Path] = DEFAULT_TEMPLATE_DIR) -> Path:
    """Make <base_dir>/templates, filling in any missing file from the shipped copies."""
    target = Path(base_dir) / TEMPLATES_DIR
    target.mkdir(parents=True, exist_ok=True)
    for name in TEMPLATE_NAMES:
        dst = target / f"{name}.png"
        if not dst.is_file():
            shutil.copy2(Path(shipped) / f"{name}.png", dst)
    return target


def reset_templates(base_dir: Union[str, Path],
                    shipped: Union[str, Path] = DEFAULT_TEMPLATE_DIR) -> Path:
    """Overwrite every template in <base_dir>/templates with the shipped copy."""
    target = Path(base_dir) / TEMPLATES_DIR
    target.mkdir(parents=True, exist_ok=True)
    for name in TEMPLATE_NAMES:
        shutil.copy2(Path(shipped) / f"{name}.png", target / f"{name}.png")
    return target


# --- capture tool ------------------------------------------------------------------


def save_template_crop(screen: np.ndarray, box: Sequence[int], name: str,
                       templates_dir: Union[str, Path]) -> Path:
    """Save screen[box] (full-resolution x0, y0, x1, y1) as templates_dir/<name>.png."""
    if name not in TEMPLATE_NAMES and not MOVE_TEMPLATE_RE.match(name):
        raise ValueError(f"unknown template name: {name}")
    x0, y0, x1, y1 = box
    if x1 - x0 < MIN_CROP_PX or y1 - y0 < MIN_CROP_PX:
        raise ValueError(f"box too small ({x1 - x0}x{y1 - y0} px)")
    crop = np.ascontiguousarray(screen[y0:y1, x0:x1, :3])
    ok, png = cv2.imencode(".png", crop)  # imencode + write_bytes copes with non-ASCII paths
    if not ok:
        raise ValueError("could not encode image")
    path = Path(templates_dir) / f"{name}.png"
    path.write_bytes(png.tobytes())
    return path


def grab_once(monitor: int, grabber_factory=None) -> Tuple[np.ndarray, dict]:
    """One screenshot of a monitor -> (BGR image, mss monitor rect with left/top/width/height)."""
    if grabber_factory is None:
        from .capture import ScreenGrabber as grabber_factory
    grabber = grabber_factory(monitor)
    try:
        screen = grabber.grab()
    finally:
        sct = getattr(getattr(grabber, "_local", None), "sct", None)
        if sct is not None:
            try:
                sct.close()
            except Exception:
                pass
    return screen, dict(grabber.monitor)


# --- test detection ----------------------------------------------------------------

def describe_detection(screen: np.ndarray, templates: Templates, classify, ocr) -> List[str]:
    """Human-readable lines describing what the bot sees on this screen."""
    state, match = classify(screen, templates)
    lines = [f"detected state: {state.value}"]
    if match is not None:
        lines.append(f"  click box: x={match.x} y={match.y} w={match.w} h={match.h} "
                     f"score={match.score:.2f} scale={match.scale:.2f}")
    scr = _Screen(screen)
    found, missing = [], []
    for name in TEMPLATE_NAMES:
        (found if _find(scr, templates, name) is not None else missing).append(name)
    lines.append("  templates seen: " + (", ".join(found) or "none"))
    if state.value == "overworld" and match is None:
        lines.append("  trainer picture not matched: the bot will click the saved trainer spot")
    lines.append("  not seen: " + (", ".join(missing) or "none"))
    try:
        levels = list(ocr(screen))
    except Exception as e:
        levels = []
        lines.append(f"  OCR error: {e!r}")
    lines.append("  OCR levels: " + (" ".join(map(str, levels)) if levels else "none read"))
    return lines


# --- building the bot --------------------------------------------------------------

class SafeMouse:
    """Wraps Mouse: pyautogui's corner failsafe stops the bot at once instead of
    counting as one of the bot's 'consecutive errors'."""

    def __init__(self, inner, on_failsafe: Optional[Callable[[], None]] = None,
                 on_click: Optional[Callable[[int, int], None]] = None):
        self.inner = inner
        self.on_failsafe = on_failsafe
        self.on_click = on_click

    def click(self, x, y):
        try:
            done = self.inner.click(x, y)
        except Exception as e:
            if type(e).__name__ != "FailSafeException":
                raise
            if self.on_failsafe is not None:
                self.on_failsafe()
            return
        if done is False:   # aborted by a stop request before the button went down
            return
        if self.on_click is not None:
            self.on_click(x, y)

    def key(self, name):
        try:
            return self.inner.key(name)
        except Exception as e:
            if type(e).__name__ != "FailSafeException":
                raise
            if self.on_failsafe is not None:
                self.on_failsafe()


def build_bot(config: Config, templates_dir: Union[str, Path], monitor: int,
              log: Callable[[str], None], on_click=None,
              grabber_factory=None, mouse_factory=None,
              templates_loader=Templates.load, **bot_kwargs) -> Bot:
    """Create the grabber, mouse and Bot. Raises on a bad monitor or missing template."""
    if grabber_factory is None:
        from .capture import ScreenGrabber as grabber_factory
    if mouse_factory is None:
        from .human import Mouse as mouse_factory
    templates = templates_loader(templates_dir)
    grabber = grabber_factory(monitor)
    holder = {}
    mouse = SafeMouse(mouse_factory(human=config.human, offset=grabber.offset,
                                    should_stop=lambda: holder["bot"]._should_stop()),
                      on_click=on_click)
    bot_kwargs.setdefault("templates_dir", Path(templates_dir))
    bot = holder["bot"] = Bot(grabber.grab, mouse, templates, config, log=log, **bot_kwargs)
    mouse.on_failsafe = lambda: bot.stop("mouse pushed into a screen corner (failsafe)")
    return bot
