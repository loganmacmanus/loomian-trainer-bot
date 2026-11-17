"""The bot's window (tkinter). Non-window logic lives in app.py.

Threads: the Tk main thread owns every widget. The bot, the F8 hotkey listener and
"Test detection" run on other threads and talk to the window only through
self.q (polled with after()).
"""
import base64
import queue
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from tkinter.scrolledtext import ScrolledText

import cv2

from . import app
from .levels import ocr_available, read_levels
from .states import TEMPLATE_NAMES, Templates, classify

try:
    from pynput import keyboard as _keyboard
    _KEYBOARD_ERROR = None
except Exception as e:  # missing package, or no display on this machine
    _keyboard = None
    _KEYBOARD_ERROR = e

CAPTURE_DELAY_MS = 3000
POLL_MS = 100
MAX_LOG_LINES = 2000


class BotWindow:
    def __init__(self, root: tk.Tk, base_dir: Path):
        self.root = root
        self.base_dir = Path(base_dir)
        self.settings_path = self.base_dir / app.SETTINGS_FILE
        self.q = queue.Queue()
        self.bot = None
        self.thread = None
        self.listener = None
        self.busy = False            # capture / test detection in progress
        self.cur_state = "-"
        self.last_action = "-"

        self.config, monitor = app.load_settings(self.settings_path, warn=self.log)
        self.monitor = monitor

        self._build()
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.report_callback_exception = self._tk_error
        root.after(POLL_MS, self._poll)
        self._startup()

    # --- layout -----------------------------------------------------------------------

    def _build(self):
        root = self.root
        root.title("Loomian Legacy trainer bot")
        root.minsize(560, 480)
        pad = {"padx": 6, "pady": 3}
        c = self.config

        settings = ttk.LabelFrame(root, text="Settings")
        settings.pack(fill="x", padx=8, pady=(8, 4))
        self.party_var = tk.StringVar(value=str(c.party_size))
        self.level_var = tk.StringVar(value=str(c.target_level))
        self.session_var = tk.StringVar(value=f"{c.session_minutes:g}")
        self.break_var = tk.StringVar(value=f"{c.break_every_min:g}")
        self.human_var = tk.BooleanVar(value=bool(c.human))
        self.monitor_var = tk.StringVar(value=str(self.monitor))
        rows = (
            ("Party size", self.party_var, "Loomians in your party (1-7)"),
            ("Target level", self.level_var, "stop when every party member reaches this"),
            ("Session minutes", self.session_var, "stop after this long (0 = no limit)"),
            ("Break every (min)", self.break_var, "take a 1-3 minute break this often (0 = never)"),
        )
        for i, (label, var, hint) in enumerate(rows):
            ttk.Label(settings, text=label).grid(row=i, column=0, sticky="w", **pad)
            ttk.Entry(settings, textvariable=var, width=8).grid(row=i, column=1, sticky="w", **pad)
            ttk.Label(settings, text=hint, foreground="gray").grid(row=i, column=2, sticky="w", **pad)
        n = len(rows)
        ttk.Label(settings, text="Monitor").grid(row=n, column=0, sticky="w", **pad)
        tk.Spinbox(settings, from_=1, to=8, width=6, textvariable=self.monitor_var).grid(
            row=n, column=1, sticky="w", **pad)
        ttk.Label(settings, text="the screen Roblox is on (1 = main)", foreground="gray").grid(
            row=n, column=2, sticky="w", **pad)
        ttk.Checkbutton(settings, text="Human-like mouse (curved moves, random delays)",
                        variable=self.human_var).grid(row=n + 1, column=0, columnspan=3,
                                                      sticky="w", **pad)

        controls = ttk.Frame(root)
        controls.pack(fill="x", padx=8, pady=4)
        self.start_btn = ttk.Button(controls, text="Start", command=self.start)
        self.start_btn.pack(side="left")
        self.stop_btn = ttk.Button(controls, text="Stop", command=self.stop, state="disabled")
        self.stop_btn.pack(side="left", padx=6)
        ttk.Label(controls, text="F8 = emergency stop", foreground="gray").pack(side="right")
        self.status_var = tk.StringVar(value="Idle")
        ttk.Label(root, textvariable=self.status_var, anchor="w").pack(fill="x", padx=10)

        tools = ttk.LabelFrame(root, text="Screen pictures (templates)")
        tools.pack(fill="x", padx=8, pady=4)
        self.template_var = tk.StringVar(value=TEMPLATE_NAMES[0])
        combo = ttk.Combobox(tools, textvariable=self.template_var, values=list(TEMPLATE_NAMES),
                             state="readonly", width=16)
        combo.grid(row=0, column=0, **pad)
        combo.bind("<<ComboboxSelected>>", lambda e: self._show_hint())
        self.capture_btn = ttk.Button(tools, text="Capture template", command=self.capture)
        self.capture_btn.grid(row=0, column=1, **pad)
        self.test_btn = ttk.Button(tools, text="Test detection", command=self.test_detection)
        self.test_btn.grid(row=0, column=2, **pad)
        self.reset_btn = ttk.Button(tools, text="Reset templates", command=self.reset)
        self.reset_btn.grid(row=0, column=3, **pad)
        self.spot_btn = ttk.Button(tools, text="Set trainer spot", command=self.set_spot)
        self.spot_btn.grid(row=2, column=0, **pad)
        self.spot_var = tk.StringVar()
        ttk.Label(tools, textvariable=self.spot_var, foreground="gray").grid(
            row=2, column=1, columnspan=3, sticky="w", **pad)
        self._show_spot()
        self.hint_var = tk.StringVar()
        ttk.Label(tools, textvariable=self.hint_var, foreground="gray", wraplength=520).grid(
            row=1, column=0, columnspan=4, sticky="w", **pad)
        self._show_hint()

        self.log_box = ScrolledText(root, height=14, state="disabled", wrap="word")
        self.log_box.pack(fill="both", expand=True, padx=8, pady=(4, 8))

    def _show_spot(self):
        spot = self.config.trainer_spot
        self.spot_var.set("trainer spot: not set - click 'Set trainer spot', then click him"
                          if spot is None else
                          f"trainer spot: {spot[0]:.3f}, {spot[1]:.3f} of the screen "
                          "(updated automatically when a click starts a fight)")

    def _show_hint(self):
        name = self.template_var.get()
        self.hint_var.set(f"{name}: drag a box around {app.TEMPLATE_HINTS.get(name, '?')}.")

    # --- startup ----------------------------------------------------------------------

    def _startup(self):
        try:
            d = app.ensure_templates(self.base_dir)
            self.log(f"templates folder: {d}")
        except Exception as e:
            self.log(f"could not set up the templates folder: {e}")
        if not ocr_available():
            self.log(app.OCR_MISSING)
        if _keyboard is None:
            self.log(f"F8 hotkey unavailable ({_KEYBOARD_ERROR}); use the Stop button, "
                     "or push the mouse into a screen corner to stop the bot")
        else:
            try:
                self.listener = _keyboard.Listener(on_press=self._on_key)
                self.listener.daemon = True
                self.listener.start()
            except Exception as e:
                self.listener = None
                self.log(f"F8 hotkey unavailable ({e}); use the Stop button, "
                         "or push the mouse into a screen corner to stop the bot")
        if self.config.trainer_spot is None:
            self.log("before starting: stand next to the trainer, click 'Set trainer spot' and click him.")
        self.log("ready. Stand next to the trainer in Roblox, press Start, then switch to Roblox.")

    def _on_key(self, key):  # pynput listener thread
        if _keyboard is not None and key == _keyboard.Key.f8:
            bot = self.bot
            if bot is not None and bot.running:
                bot.stop("F8 pressed")

    # --- thread-safe messaging ----------------------------------------------------------

    def log(self, msg: str):
        """Safe from any thread."""
        self.q.put(("log", str(msg)))

    def _on_click(self, x, y):  # bot thread
        self.q.put(("click", (x, y)))

    def _poll(self):
        """Drain the message queue; always re-arms itself, even if handling fails."""
        try:
            for _ in range(500):  # bounded so a flood of messages can't starve Tk
                try:
                    kind, data = self.q.get_nowait()
                except queue.Empty:
                    break
                try:
                    self._handle(kind, data)
                except Exception as e:  # not self.log(): that would requeue forever
                    print(f"window error handling {kind!r}: {e!r}", file=sys.stderr)
            for update in (self._update_status, self._update_buttons):
                try:
                    update()
                except Exception as e:
                    print(f"window error in {update.__name__}: {e!r}", file=sys.stderr)
        finally:
            self.root.after(POLL_MS, self._poll)

    def _handle(self, kind, data):
        if kind == "log":
            self._append_log(data)
        elif kind == "click":
            self.last_action = f"clicked {self.cur_state} at {data}"
        elif kind == "done":
            self._bot_done(data)
        elif kind == "busy_done":
            self.busy = False

    def _append_log(self, msg: str):
        if msg.startswith("state: "):
            self.cur_state = msg[len("state: "):]
        else:
            self.last_action = msg
        box = self.log_box
        box.configure(state="normal")
        box.insert("end", time.strftime("%H:%M:%S ") + msg + "\n")
        lines = int(box.index("end-1c").split(".")[0])
        if lines > MAX_LOG_LINES:
            box.delete("1.0", f"{lines - MAX_LOG_LINES}.0")
        box.see("end")
        box.configure(state="disabled")

    def _running(self) -> bool:
        return self.thread is not None and self.thread.is_alive()

    def _update_status(self):
        head = "Running" if self._running() else "Stopped"
        self.status_var.set(f"{head}  |  State: {self.cur_state}  |  Last: {self.last_action}")

    def _update_buttons(self):
        running = self._running()
        self.start_btn.configure(state="disabled" if running or self.busy else "normal")
        self.stop_btn.configure(state="normal" if running else "disabled")
        tool_state = "disabled" if running or self.busy else "normal"
        for b in (self.capture_btn, self.test_btn, self.reset_btn, self.spot_btn):
            b.configure(state=tool_state)

    def _tk_error(self, exc, val, tb):
        self.log(f"internal error: {val!r}")

    # --- settings -----------------------------------------------------------------------

    def _read_fields(self):
        """(Config, monitor) from the fields; raises ValueError with a friendly message."""
        cfg = app.config_from_fields(self.config, self.party_var.get(), self.level_var.get(),
                                     self.session_var.get(), self.break_var.get(),
                                     self.human_var.get())
        return cfg, app.parse_monitor(self.monitor_var.get())

    def _save_settings(self):
        try:
            app.save_settings(self.settings_path, self.config, self.monitor)
        except Exception as e:
            self.log(f"could not save settings: {e}")

    # --- start / stop -------------------------------------------------------------------

    def start(self):
        if self._running() or self.busy:
            return
        try:
            self.config, self.monitor = self._read_fields()
        except ValueError as e:
            self.log(f"cannot start: {e}")
            return
        if not ocr_available() and not messagebox.askokcancel(
                "Tesseract not found", app.OCR_MISSING_CONFIRM, parent=self.root):
            self.log("start cancelled: Tesseract not found")
            return
        self._save_settings()
        try:
            tdir = app.ensure_templates(self.base_dir)
            bot = app.build_bot(self.config, tdir, self.monitor, self.log, on_click=self._on_click)
        except Exception as e:
            self.log(f"cannot start: {e}")
            return
        self.bot = bot
        stop_event = threading.Event()  # fresh per run: Bot.stop() sets it
        self.thread = threading.Thread(target=self._run_bot, args=(bot, stop_event),
                                       name="bot", daemon=True)
        self.cur_state, self.last_action = "-", "started"
        self.thread.start()
        self.log(f"started on monitor {self.monitor} (party {self.config.party_size}, "
                 f"target Lv{self.config.target_level}, "
                 f"human-like {'on' if self.config.human else 'off'}). Switch to Roblox now.")
        self._update_buttons()
        self.root.iconify()  # get out of the way so the bot sees the game

    def _run_bot(self, bot, stop_event):  # bot thread
        reason = None
        try:
            reason = bot.run(stop_event)
        except Exception as e:
            reason = f"crashed: {e!r}"
        finally:
            self.q.put(("done", reason or bot.stop_reason or "finished"))

    def _bot_done(self, reason):
        bot = self.bot
        if bot is not None and bot.config.trainer_spot != self.config.trainer_spot:
            self.config.trainer_spot = bot.config.trainer_spot   # keep what the bot learned
            self._save_settings()
            self._show_spot()
        self.log(f"bot stopped: {reason}")
        self.last_action = f"stopped: {reason}"
        self.root.deiconify()
        self.root.lift()

    def stop(self):
        bot = self.bot
        if bot is not None and bot.running:
            bot.stop("Stop button pressed")

    # --- capture template ---------------------------------------------------------------

    def _delayed_grab(self, then, what: str):
        """Hide the window, wait so the user can switch to Roblox, grab, call then(...)."""
        try:
            monitor = app.parse_monitor(self.monitor_var.get())
        except ValueError as e:
            self.log(str(e))
            return
        self.busy = True
        self._update_buttons()
        self.log(f"{what}: switch to Roblox, taking a screenshot in "
                 f"{CAPTURE_DELAY_MS // 1000} seconds...")
        self.root.after(200, self.root.withdraw)  # let the log line show first

        def grab():
            try:
                screen, mon = app.grab_once(monitor)
            except Exception as e:
                self._show_again()
                self.busy = False
                self.log(f"{what} failed: could not grab monitor {monitor}: {e}")
                return
            try:
                then(screen, mon)
            except Exception as e:
                self._show_again()
                self.busy = False
                self.log(f"{what} failed: {e!r}")

        self.root.after(CAPTURE_DELAY_MS, grab)

    def _show_again(self):
        self.root.deiconify()
        self.root.lift()

    def capture(self):
        name = self.template_var.get()
        if name not in TEMPLATE_NAMES:
            self.log("pick a template name first")
            return
        self._delayed_grab(lambda screen, mon: CaptureOverlay(self, screen, mon, name),
                           f"capture {name}")

    def set_spot(self):
        self._delayed_grab(lambda screen, mon: SpotOverlay(self, screen, mon), "set trainer spot")

    def spot_chosen(self, spot):
        self.config.trainer_spot = spot
        self._save_settings()
        self._show_spot()
        self.capture_finished(f"trainer spot saved: {spot[0]:.3f}, {spot[1]:.3f}. "
                              "Keep the camera where it is while the bot runs.")

    def capture_finished(self, message: str):
        self._show_again()
        self.busy = False
        self.log(message)

    # --- test detection -----------------------------------------------------------------

    def test_detection(self):
        def analyse(screen, mon):
            self._show_again()

            def work():  # worker thread: matching + OCR can take a few seconds
                try:
                    templates = Templates.load(app.ensure_templates(self.base_dir))
                    for line in app.describe_detection(screen, templates, classify, read_levels):
                        self.log(line)
                except Exception as e:
                    self.log(f"test detection failed: {e}")
                finally:
                    self.q.put(("busy_done", None))

            self.log(f"analysing a {screen.shape[1]}x{screen.shape[0]} screenshot...")
            threading.Thread(target=work, name="detect", daemon=True).start()

        self._delayed_grab(analyse, "test detection")

    # --- reset / close ------------------------------------------------------------------

    def reset(self):
        if not messagebox.askyesno(
                "Reset templates",
                "Replace every captured template with the original shipped pictures?",
                parent=self.root):
            return
        try:
            d = app.reset_templates(self.base_dir)
            self.log(f"templates in {d} reset to the shipped pictures")
        except Exception as e:
            self.log(f"reset failed: {e}")

    def on_close(self):
        bot = self.bot
        if bot is not None and bot.running:
            bot.stop("window closed")
        thread = self.thread
        if thread is not None and thread.is_alive():
            # let a click in progress finish (never exit between mouseDown and mouseUp)
            thread.join(app.CLOSE_JOIN_S)
        try:
            self.config, self.monitor = self._read_fields()
        except ValueError:
            pass  # keep the last valid settings
        self._save_settings()
        if self.listener is not None:
            try:
                self.listener.stop()
            except Exception:
                pass
        self.root.destroy()


class CaptureOverlay:
    """Full-screen screenshot; drag a box, release (or Enter) saves, Esc cancels."""

    def __init__(self, win: BotWindow, screen, mon: dict, name: str):
        self.win, self.screen, self.name = win, screen, name
        self.rect = None
        self.start = None
        self.done = False
        ih, iw = screen.shape[:2]
        mw, mh = int(mon.get("width", iw)), int(mon.get("height", ih))
        self.scale = app.fit_scale(iw, ih, mw, mh)
        dw, dh = max(1, round(iw * self.scale)), max(1, round(ih * self.scale))
        disp = screen if self.scale == 1.0 else cv2.resize(screen, (dw, dh),
                                                            interpolation=cv2.INTER_AREA)
        ok, png = cv2.imencode(".png", disp)
        if not ok:
            win.capture_finished("capture failed: could not encode the screenshot")
            return

        self.photo = tk.PhotoImage(master=win.root,
                                   data=base64.b64encode(png.tobytes()).decode("ascii"))
        top = self.top = tk.Toplevel(win.root)
        top.overrideredirect(True)
        top.geometry(f"{mw}x{mh}+{int(mon.get('left', 0))}+{int(mon.get('top', 0))}")
        top.attributes("-topmost", True)
        cv = self.canvas = tk.Canvas(top, width=mw, height=mh, highlightthickness=0,
                                     background="black", cursor="crosshair")
        cv.pack(fill="both", expand=True)
        cv.create_image(0, 0, anchor="nw", image=self.photo)
        hint = self._hint(name)
        text = cv.create_text(16, 16, anchor="nw", text=hint, fill="white",
                              font=("Segoe UI", 14, "bold"), width=max(300, mw - 40))
        x0, y0, x1, y1 = cv.bbox(text)
        bg = cv.create_rectangle(x0 - 8, y0 - 6, x1 + 8, y1 + 6, fill="black", outline="yellow")
        cv.tag_raise(text, bg)
        self.box_id = None

        cv.bind("<ButtonPress-1>", self._press)
        cv.bind("<B1-Motion>", self._drag)
        cv.bind("<ButtonRelease-1>", self._release)
        cv.bind("<ButtonPress-3>", lambda e: self._cancel())
        top.bind("<Escape>", lambda e: self._cancel())
        top.bind("<Return>", lambda e: self._save())
        top.lift()
        top.focus_force()
        try:
            top.grab_set()
        except tk.TclError:
            pass

    def _hint(self, name):
        return (f"Capture '{name}': drag a box around {app.TEMPLATE_HINTS.get(name, name)}. "
                "Release to save.  Esc or right-click = cancel.")

    def _press(self, e):
        self.start = (e.x, e.y)
        self.rect = (e.x, e.y, e.x, e.y)
        if self.box_id is not None:
            self.canvas.delete(self.box_id)
        self.box_id = self.canvas.create_rectangle(e.x, e.y, e.x, e.y, outline="red", width=2)

    def _drag(self, e):
        if self.start is None:
            return
        self.rect = (self.start[0], self.start[1], e.x, e.y)
        self.canvas.coords(self.box_id, *self.rect)

    def _release(self, e):
        if self.start is None:
            return
        self.rect = (self.start[0], self.start[1], e.x, e.y)
        self.start = None
        self._save()

    def _save(self):
        if self.done or self.rect is None:
            return
        ih, iw = self.screen.shape[:2]
        box = app.display_to_full(self.rect, self.scale, iw, ih)
        try:
            path = app.save_template_crop(self.screen, box, self.name,
                                          app.ensure_templates(self.win.base_dir))
        except ValueError as e:
            self.canvas.itemconfigure(self.box_id, outline="orange")
            self.win.log(f"not saved ({e}); drag a bigger box, or Esc to cancel")
            return
        except Exception as e:
            self._close(f"capture failed: {e}")
            return
        x0, y0, x1, y1 = box
        self._close(f"saved {path} ({x1 - x0}x{y1 - y0} px). Use Test detection to check it.")

    def _cancel(self):
        self._close(f"capture of {self.name} cancelled")

    def _close(self, message: str):
        if self.done:
            return
        self.done = True
        try:
            self.top.grab_release()
        except tk.TclError:
            pass
        self.top.destroy()
        self.win.capture_finished(message)


class SpotOverlay(CaptureOverlay):
    """Full-screen screenshot; click the trainer to save his spot, Esc cancels."""

    def __init__(self, win: BotWindow, screen, mon: dict):
        super().__init__(win, screen, mon, "trainer spot")

    def _hint(self, name):
        return ("Click the middle of the trainer's body. "
                "Esc or right-click = cancel.")

    def _press(self, e):
        pass

    def _drag(self, e):
        pass

    def _release(self, e):
        if self.done:
            return
        ih, iw = self.screen.shape[:2]
        fx, fy = app.display_point_to_fraction(e.x, e.y, self.scale, iw, ih)
        self.done = True
        try:
            self.top.grab_release()
        except tk.TclError:
            pass
        self.top.destroy()
        self.win.spot_chosen((fx, fy))

    def _save(self):
        pass


def main(base_dir) -> None:
    root = tk.Tk()
    BotWindow(root, Path(base_dir))
    root.mainloop()
