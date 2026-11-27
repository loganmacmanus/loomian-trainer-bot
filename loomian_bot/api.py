"""Bridge between the window (ui/, via pywebview js_api) and the bot.

Every public method is callable from JavaScript as `pywebview.api.<name>(...)` and
returns plain JSON-able data. pywebview runs each call on its own thread, so this class
guards shared state with a lock. Nothing here needs a window: tests drive it directly
with a fake bot_factory.
"""
import base64
import collections
import threading
import time
from dataclasses import replace
from pathlib import Path
from typing import Callable, Optional

import cv2
import numpy as np

from . import app, paths
from .history import History
from .levels import ocr_available, read_levels
from .moves import slug
from .notify import Notifier, valid_webhook
from .states import TEMPLATE_NAMES, Templates, classify
from .stats import SessionStats

LOG_LINES = 200
THUMB_W = 480
SETUP_W = 1600            # setup screenshots are sent to the page at most this wide
SETUP_DELAY_S = 3.0
AUTOSAVE_S = 300.0
CLOSE_JOIN_S = app.CLOSE_JOIN_S
USER_STOPS = ("stopped by user", "Stop button pressed", "F8 pressed", "window closed")
SCREENSHOT_DIR = "screenshots"
# The only pages the window may open (in the user's browser).
LINKS = ("https://support.discord.com/hc/en-us/articles/228383668",
         "https://developer.microsoft.com/microsoft-edge/webview2/")


def _data_url(img: np.ndarray, quality: int = 80) -> Optional[str]:
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        return None
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")


def _shrink_to(img: np.ndarray, width: int):
    h, w = img.shape[:2]
    k = min(1.0, width / float(w))
    if k < 1.0:
        img = cv2.resize(img, (max(1, int(w * k)), max(1, int(h * k))),
                         interpolation=cv2.INTER_AREA)
    return img, k


def default_bot_factory(config, templates_dir, monitor, log, on_event):
    from .watchdog import Watchdog
    return app.build_bot(config, templates_dir, monitor, log, on_event=on_event,
                         watchdog=Watchdog())


class Api:
    def __init__(self, data_dir: Optional[Path] = None, bot_factory: Callable = None,
                 grab_once: Callable = None, notifier_factory: Callable = Notifier,
                 clock: Callable[[], float] = time.time, sleep: Callable = time.sleep,
                 ocr_check: Callable[[], bool] = ocr_available):
        self._data = Path(data_dir) if data_dir is not None else paths.data_dir()
        self._data.mkdir(parents=True, exist_ok=True)
        self._bot_factory = bot_factory or default_bot_factory
        self._grab_once = grab_once or app.grab_once
        self._notifier_factory = notifier_factory
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.RLock()
        self._log = collections.deque(maxlen=LOG_LINES)
        self._win = None                 # pywebview window (run.py): minimised while the bot plays

        self._settings_path = self._data / app.SETTINGS_FILE
        self._config, self._monitor = app.load_settings(self._settings_path, warn=self.log)
        self._extras = app.load_extras(self._settings_path)
        self._history = History(self._data / "history.db", log=self.log)
        self._notifier = self._make_notifier()

        self._bot = None
        self._thread: Optional[threading.Thread] = None
        self._stats: Optional[SessionStats] = None
        self._session_id: Optional[int] = None
        self._last_save = 0.0
        self._last_click = None
        self._thumb = None                 # (id of the screen it came from, data URL)
        self._setup_screen = None          # full-resolution screenshot for Setup
        self._watchdog_shot: Optional[Path] = None
        self._ocr_ok = bool(ocr_check())
        self._templates_dir = self._ensure_templates()
        if not self._ocr_ok:
            self.log(app.OCR_MISSING)
        if self._config.trainer_spot is None:
            self.log("Before starting: stand next to the trainer, then Setup > Set trainer spot.")
        self.log("Ready. Stand next to the trainer in Roblox and press Start.")

    # --- helpers ---------------------------------------------------------------------

    def _set_window(self, window) -> None:
        self._win = window

    def log(self, msg: str) -> None:
        """Safe from any thread."""
        line = f"{time.strftime('%H:%M:%S')}  {msg}"
        with self._lock:
            self._log.append(line)

    def _ensure_templates(self) -> Path:
        try:
            return app.ensure_templates(self._data)
        except Exception as e:
            self.log(f"could not set up the templates folder: {e}")
            return self._data / app.TEMPLATES_DIR

    def _make_notifier(self):
        return self._notifier_factory(self._extras.get("webhook_url") or None, log=self.log)

    def _save_settings_file(self) -> None:
        try:
            app.save_settings(self._settings_path, self._config, self._monitor, self._extras)
        except Exception as e:
            self.log(f"could not save settings: {e}")

    def _running(self) -> bool:
        t = self._thread
        return t is not None and t.is_alive()

    def _status(self) -> str:
        if not self._running():
            return "stopped"
        bot = self._bot
        return "paused" if bot is not None and bot.paused else "running"

    def _window(self, action: str) -> None:
        w = self._win
        if w is None:
            return
        try:
            getattr(w, action)()
        except Exception:
            pass

    # --- run control -----------------------------------------------------------------

    def start(self, confirm_no_ocr: bool = False) -> dict:
        with self._lock:
            if self._running():
                return {"ok": False, "error": "The bot is already running."}
            if not self._ocr_ok and not confirm_no_ocr:
                return {"ok": False, "confirm": app.OCR_MISSING_CONFIRM}
            if self._config.trainer_spot is None:
                return {"ok": False,
                        "error": "Set the trainer spot first (Setup page > Set trainer spot)."}
            self._templates_dir = self._ensure_templates()
            try:
                bot = self._bot_factory(replace(self._config), self._templates_dir, self._monitor,
                                        self.log, self._on_event)
            except Exception as e:
                self.log(f"cannot start: {e}")
                return {"ok": False, "error": f"Cannot start: {e}"}
            self._bot = bot
            self._stats = SessionStats(started_at=self._clock())
            self._session_id = None
            self._last_save = self._clock()
            self._watchdog_shot = None
            stop_event = threading.Event()
            self._thread = threading.Thread(target=self._run_bot, args=(bot, stop_event),
                                           name="bot", daemon=True)
            self._thread.start()
        self.log(f"Started on monitor {self._monitor}: move '{self._config.move_name}', party "
                 f"{self._config.party_size}, target Lv{self._config.target_level}. "
                 "Switch to Roblox now. F7 pauses, F8 stops.")
        self._window("minimize")
        return {"ok": True}

    def _run_bot(self, bot, stop_event) -> None:   # bot thread
        from .capture import lower_thread_priority
        lower_thread_priority()
        reason = None
        try:
            reason = bot.run(stop_event)
        except Exception as e:
            reason = f"crashed: {e!r}"
            self.log(f"bot crashed: {e!r}")
        finally:
            self._finish(bot, reason or bot.stop_reason or "finished")

    def _finish(self, bot, reason: str) -> None:
        with self._lock:
            stats = self._stats
            if stats is not None:
                stats.apply("stopped", {"reason": reason}, self._clock())
            if bot.config.trainer_spot != self._config.trainer_spot:
                self._config = replace(self._config, trainer_spot=bot.config.trainer_spot)
                self._save_settings_file()
        self._save_session()
        self.log(f"Bot stopped: {reason}")
        if reason not in USER_STOPS:
            self._alert_stop(reason)
        self._window("restore")

    def _alert_stop(self, reason: str) -> None:
        stats = self._stats
        summary = ""
        if stats is not None:
            summary = f"\nFights won: {stats.fights}. Levels gained: {stats.levels_gained()}."
        shot = None
        if self._extras.get("alert_screenshot"):
            bot = self._bot
            shot = getattr(bot, "last_screen", None)
        title = "Target reached" if reason == "target reached" else "Loomian Trainer Bot stopped"
        self._notifier.notify(title, f"Reason: {reason}{summary}", screenshot=shot)

    def pause_toggle(self) -> dict:
        bot = self._bot
        if bot is None or not self._running():
            return {"ok": False, "status": "stopped"}
        bot.toggle_pause()
        return {"ok": True, "status": self._status()}

    def stop(self, reason: str = "Stop button pressed") -> dict:
        bot = self._bot
        if bot is not None and self._running():
            bot.stop(reason)
        return {"ok": True}

    def _on_event(self, kind: str, data: dict) -> None:   # bot thread
        now = self._clock()
        with self._lock:
            if self._stats is not None:
                self._stats.apply(kind, data, now)
        if kind == "click":
            self._last_click = (data.get("x"), data.get("y"))
        elif kind == "watchdog":
            self._save_watchdog_shot(data.get("screen"))
        elif kind == "levels":
            pass
        self._maybe_autosave()

    def _save_watchdog_shot(self, screen) -> None:
        if screen is None:
            return
        try:
            d = self._data / SCREENSHOT_DIR
            d.mkdir(parents=True, exist_ok=True)
            path = d / f"watchdog-{time.strftime('%Y%m%d-%H%M%S')}.png"
            ok, png = cv2.imencode(".png", screen)
            if ok:
                path.write_bytes(png.tobytes())
                self._watchdog_shot = path
                self.log(f"watchdog screenshot saved: {path.name}")
        except Exception as e:
            self.log(f"could not save the watchdog screenshot: {e}")

    def _maybe_autosave(self) -> None:
        if self._stats is None or not self._running():
            return
        if self._clock() - self._last_save >= AUTOSAVE_S:
            self._save_session()

    def _save_session(self) -> None:
        with self._lock:
            stats = self._stats
            if stats is None:
                return
            self._last_save = self._clock()
            sid = self._history.save(stats, self._session_id)
            if sid is not None:
                self._session_id = sid

    # --- state for the Run page ------------------------------------------------------

    def get_state(self) -> dict:
        self._maybe_autosave()
        now = self._clock()
        with self._lock:
            bot, stats = self._bot, self._stats
            log = list(self._log)
        status = self._status()
        levels = []
        if bot is not None and bot.levels:
            levels = list(bot.levels)
        elif stats is not None:
            levels = list(stats.levels_last)
        fights = stats.fights if stats is not None else 0
        return {
            "status": status,
            "stop_reason": getattr(bot, "stop_reason", None) if status == "stopped" else None,
            "state": (bot.last_state.value if bot is not None and bot.last_state is not None
                      else None),
            "fights": fights,
            "levels": levels,
            "target": self._config.target_level,
            "party_size": self._config.party_size,
            "move_name": self._config.move_name,
            "runtime_s": round(stats.active_s(now), 1) if stats is not None else 0.0,
            "fights_per_hour": round(stats.per_hour(fights, now), 1) if stats else 0.0,
            "xp_per_hour": round(stats.per_hour(stats.xp_gained, now)) if stats else 0,
            "xp_gained": stats.xp_gained if stats is not None else 0,
            "levels_gained": stats.levels_gained() if stats is not None else 0,
            "log": log,
            "thumb": self._make_thumb(bot),
            "spot": list(self._config.trainer_spot) if self._config.trainer_spot else None,
            "ocr_ok": self._ocr_ok,
        }

    def _make_thumb(self, bot) -> Optional[str]:
        screen = getattr(bot, "last_screen", None) if bot is not None else None
        if screen is None:
            return self._thumb[1] if self._thumb else None
        match = getattr(bot, "last_match", None)
        key = (id(screen), match)
        if self._thumb is not None and self._thumb[0] == key:
            return self._thumb[1]
        img, k = _shrink_to(screen, THUMB_W)
        img = np.ascontiguousarray(img)
        if match is not None:
            x0, y0 = int(match.x * k), int(match.y * k)
            x1, y1 = int((match.x + match.w) * k), int((match.y + match.h) * k)
            cv2.rectangle(img, (x0, y0), (x1, y1), (255, 120, 220), 2)
        url = _data_url(img, 70)
        self._thumb = (key, url)
        return url

    # --- settings --------------------------------------------------------------------

    def get_settings(self) -> dict:
        c = self._config
        return {
            "party_size": c.party_size, "target_level": c.target_level,
            "unknown_timeout_s": c.unknown_timeout_s, "human": c.human,
            "session_minutes": c.session_minutes, "break_every_min": c.break_every_min,
            "break_len_min": list(c.break_len_min), "move_name": c.move_name,
            "trainer_spot": list(c.trainer_spot) if c.trainer_spot else None,
            "monitor": self._monitor,
            "webhook_url": self._extras.get("webhook_url", ""),
            "alert_screenshot": bool(self._extras.get("alert_screenshot")),
            "data_dir": str(self._data), "ocr_ok": self._ocr_ok,
        }

    def save_settings(self, d: dict) -> dict:
        try:
            d = dict(d or {})
            c = self._config
            num = app._number
            lo, hi = (d.get("break_len_min") or list(c.break_len_min))[:2]
            lo, hi = num(lo, "Break length (min)", float, 0.1, 120), num(
                hi, "Break length (max)", float, 0.1, 120)
            if hi < lo:
                raise ValueError("Break length: the maximum must not be below the minimum")
            move = " ".join(str(d.get("move_name", c.move_name)).split())
            if not move or len(move) > 40:
                raise ValueError("Move name must be 1 to 40 characters")
            webhook = str(d.get("webhook_url", self._extras.get("webhook_url", "")) or "").strip()
            if webhook and not valid_webhook(webhook):
                raise ValueError("The Discord webhook URL must start with "
                                 "https://discord.com/api/webhooks/")
            new = replace(
                c,
                party_size=num(d.get("party_size", c.party_size), "Party size", int, 1, 7),
                target_level=num(d.get("target_level", c.target_level), "Target level",
                                 int, 1, 100),
                unknown_timeout_s=num(d.get("unknown_timeout_s", c.unknown_timeout_s),
                                      "Unrecognised-screen timeout", float, 10, 300),
                session_minutes=num(d.get("session_minutes", c.session_minutes),
                                    "Session minutes", float, 0, 24 * 60),
                break_every_min=num(d.get("break_every_min", c.break_every_min),
                                    "Break every", float, 0, 24 * 60),
                break_len_min=(lo, hi),
                human=bool(d.get("human", c.human)),
                move_name=move,
            )
            monitor = app.parse_monitor(d.get("monitor", self._monitor))
        except (ValueError, TypeError) as e:
            return {"ok": False, "error": str(e)}
        with self._lock:
            self._config, self._monitor = new, monitor
            self._extras = {"webhook_url": webhook,
                           "alert_screenshot": bool(d.get("alert_screenshot",
                                                          self._extras.get("alert_screenshot")))}
            self._notifier = self._make_notifier()
            self._save_settings_file()
        note = " They apply from the next Start." if self._running() else ""
        self.log("Settings saved." + note)
        return {"ok": True, "settings": self.get_settings()}

    # --- setup -----------------------------------------------------------------------

    def screenshot_for_setup(self) -> dict:
        """Hide the window, wait 3 s for the user to show Roblox, grab, show the window."""
        if self._running():
            return {"ok": False, "error": "Stop the bot first."}
        self._window("minimize")
        try:
            self._sleep(SETUP_DELAY_S)
            screen, _mon = self._grab_once(self._monitor)
        except Exception as e:
            return {"ok": False, "error": f"Could not grab monitor {self._monitor}: {e}"}
        finally:
            self._window("restore")
        self._setup_screen = screen
        img, _k = _shrink_to(screen, SETUP_W)
        return {"ok": True, "img": _data_url(img, 85), "w": int(screen.shape[1]),
                "h": int(screen.shape[0])}

    def set_trainer_spot(self, fx: float, fy: float) -> dict:
        try:
            fx, fy = float(fx), float(fy)
        except (TypeError, ValueError):
            return {"ok": False, "error": "bad point"}
        if not (0 <= fx <= 1 and 0 <= fy <= 1):
            return {"ok": False, "error": "The point must be on the screenshot."}
        with self._lock:
            self._config = replace(self._config, trainer_spot=(round(fx, 4), round(fy, 4)))
            self._save_settings_file()
        self.log(f"Trainer spot saved: {fx:.3f}, {fy:.3f}. Keep the camera where it is.")
        return {"ok": True, "spot": [round(fx, 4), round(fy, 4)]}

    def templates(self) -> list:
        out = [{"name": n, "hint": app.TEMPLATE_HINTS.get(n, "")} for n in TEMPLATE_NAMES]
        move = f"move_{slug(self._config.move_name)}"
        out.insert(0, {"name": move, "hint": f"optional - the '{self._config.move_name}' move "
                                             "button's name, used if OCR can't read it"})
        return out

    def save_template(self, name: str, box) -> dict:
        """box = [x0, y0, x1, y1] as fractions of the last setup screenshot."""
        screen = self._setup_screen
        if screen is None:
            return {"ok": False, "error": "Take a screenshot first."}
        try:
            h, w = screen.shape[:2]
            x0, y0, x1, y1 = (float(v) for v in box)
            x0, x1 = sorted((x0, x1))
            y0, y1 = sorted((y0, y1))
            px = (int(round(max(0, x0) * w)), int(round(max(0, y0) * h)),
                  int(round(min(1, x1) * w)), int(round(min(1, y1) * h)))
            path = app.save_template_crop(screen, px, str(name), self._templates_dir)
        except Exception as e:
            return {"ok": False, "error": str(e)}
        self.log(f"Template saved: {path.name} ({px[2] - px[0]}x{px[3] - px[1]} px)")
        return {"ok": True}

    def reset_templates(self) -> dict:
        try:
            app.reset_templates(self._data)
        except Exception as e:
            return {"ok": False, "error": str(e)}
        self.log("Templates reset to the shipped pictures.")
        return {"ok": True}

    def test_detection(self) -> list:
        shot = self.screenshot_for_setup()
        if not shot.get("ok"):
            return [shot.get("error", "screenshot failed")]
        screen = self._setup_screen
        try:
            templates = Templates.load(self._templates_dir)
            lines = app.describe_detection(screen, templates, classify, read_levels)
            state, match = classify(screen, templates)
            if state.value == "move_list" and match is not None:
                from .moves import find_move
                m = find_move(screen, match, self._config.move_name, self._templates_dir)
                lines.append(f"  move '{self._config.move_name}': "
                             + (f"found at x={m.x} y={m.y}" if m else "NOT found"))
        except Exception as e:
            lines = [f"test detection failed: {e}"]
        for line in lines:
            self.log(line)
        return lines

    def test_discord(self) -> dict:
        ok, msg = self._make_notifier().test()
        self.log(f"Discord test: {msg}")
        return {"ok": ok, "message": msg}

    def history(self) -> dict:
        h = self._history
        recent = []
        for row in h.recent(50):
            secs = max(0.0, (row["ended_at"] or row["started_at"]) - row["started_at"])
            hours = secs / 3600.0
            row = dict(row)
            row["hours"] = round(hours, 2)
            row["fights_per_hour"] = round(row["fights"] / hours, 1) if secs >= 60 else 0.0
            row["xp_per_hour"] = round(row["xp_gained"] / hours) if secs >= 60 else 0
            recent.append(row)
        return {"available": h.available, "recent": recent, "totals": h.totals(),
                "error": h.error}

    def open_link(self, url: str) -> dict:
        """Open one of the app's help links in the default browser (nothing else)."""
        if url not in LINKS:
            return {"ok": False, "error": "unknown link"}
        try:
            import webbrowser
            webbrowser.open(url)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def open_data_folder(self) -> dict:
        try:
            import os
            os.startfile(str(self._data))   # Windows only
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # --- closing ---------------------------------------------------------------------

    def shutdown(self) -> None:
        """Window closing: stop the bot, let a click finish, save the session and settings."""
        bot, thread = self._bot, self._thread
        if bot is not None and thread is not None and thread.is_alive():
            bot.stop("window closed")
            thread.join(CLOSE_JOIN_S)   # never exit between mouseDown and mouseUp
        self._save_session()
        self._save_settings_file()
        try:
            self._notifier.flush(2.0)
        except Exception:
            pass


# Methods the page may call (checked by tests/test_ui_static.py).
PUBLIC = tuple(n for n in dir(Api) if not n.startswith("_") and callable(getattr(Api, n)))
