"""The bot loop: observe the screen, decide, click."""
import random
import sys
import time
from typing import Callable, Dict, Optional

from . import moves
from .config import Config
from .human import human_delay, jitter_point
from .levels import read_levels, read_xp, target_reached
from .states import DEFAULT_TEMPLATE_DIR, State, classify as default_classify
from .vision import Match

STABLE_PX = 3            # MOVE_LIST / BATTLE_MENU must not move more than this between frames
CLICK_COOLDOWN_S = 1.2   # same state is not clicked again within this time
OVERWORLD_SETTLE_S = 1.5
OVERWORLD_FRAMES = 3
TRAINER_RETRY_S = 4.0     # wait this long for a fight to start before trying the next spot
# Click offsets around the saved trainer spot, in pixels on a 1080-pixel-tall screen
# (scaled to the real screen). The trainer drifts a little between fights.
SPOT_OFFSETS = ((0, 0), (0, -35), (0, 35), (-35, 0), (35, 0), (0, -70), (0, 70),
                (-70, 0), (70, 0), (-50, -50), (50, -50), (-50, 50), (50, 50))
SPOT_BOX_PX = 9           # human-mode jitter box around a spot click (about +/-2 px)
STUCK_CLICKS = 6         # the 6th click on an unchanged state stops the bot instead
OCR_EVERY_S = 2.0
MOVE_MISSES = 3          # the move list held still this many frames without the move: stop
MAX_ERRORS = 5
SLEEP_CHUNK_S = 0.1    # sleeps longer than CHUNKED_ABOVE_S are cut into chunks this long
CHUNKED_ABOVE_S = 0.2

# Screens where OCR is skipped: menus and prompts never show the XP panel.
NO_OCR = {State.MOVE_LIST, State.BATTLE_MENU, State.EVOLVING, State.REASSIGN,
          State.SWITCH_PROMPT, State.REMATCH, State.MASTERY}
# Panels that slide or grow in: click only once the button holds still between frames.
NEEDS_STABLE = (State.MOVE_LIST, State.BATTLE_MENU, State.MASTERY)

CLICK_LABELS = {
    State.REASSIGN: "reassign_no",
    State.SWITCH_PROMPT: "switch_no",
    State.REMATCH: "rematch_yes",
    State.MASTERY: "mastery_ok",
    State.TEXT: "text",
    State.BATTLE_MENU: "fight",
    State.OVERWORLD: "trainer",
}


def _near(a, b) -> bool:
    return abs(a[0] - b[0]) <= STABLE_PX and abs(a[1] - b[1]) <= STABLE_PX


def default_alert() -> None:
    """Audible alert: three beeps on Windows, terminal bell elsewhere."""
    try:
        if sys.platform == "win32":
            import winsound
            for _ in range(3):
                winsound.Beep(880, 300)
        else:
            print("\a", end="", flush=True)
    except Exception:
        pass


class Bot:
    def __init__(self, grab, mouse, templates, config: Config,
                 clock: Callable[[], float] = time.monotonic, sleep=time.sleep,
                 ocr=read_levels, classify=default_classify, alert=default_alert,
                 log=print, rng: Optional[random.Random] = None,
                 templates_dir=DEFAULT_TEMPLATE_DIR,
                 on_event: Optional[Callable[[str, dict], None]] = None,
                 xp_ocr=read_xp, watchdog=None):
        self.grab = grab
        self.mouse = mouse
        self.templates = templates
        self.config = config
        self.clock = clock
        self.sleep = sleep
        self.ocr = ocr
        self.classify = classify
        self.alert = alert
        self.log = log
        self.rng = rng or random.Random()
        self.templates_dir = templates_dir   # move_<name>.png fallbacks live here
        self.on_event = on_event
        self.xp_ocr = xp_ocr
        self.watchdog = watchdog

        self.running = True
        self.stop_reason: Optional[str] = None
        self.levels = []
        self.target_hit = False
        self.paused = False
        self.fights_started = 0
        self.fights_won = 0

        self._stop_event = None
        self._session_start: Optional[float] = None
        self._play_start: Optional[float] = None
        self._state: Optional[State] = None
        self._prev_center = None          # (state, center) of the previous frame
        self._last_click: Dict[State, float] = {}
        self._unknown_since: Optional[float] = None
        self._ow_since: Optional[float] = None
        self._ow_frames = 0
        self._trainer_clicks = 0
        self._last_trainer_click: Optional[float] = None
        self._last_trainer_point = None   # (x, y) of the last trainer click, until a fight starts
        self._screen_wh = None            # (width, height) of the latest screenshot
        self._screen = None
        self.last_screen = self.last_state = self.last_match = None
        self._last_ocr: Optional[float] = None
        self._last_qualifying: Optional[float] = None
        self._errors = 0
        self._stuck_state: Optional[State] = None   # state clicked with no change since
        self._stuck_clicks = 0
        self._move_misses = 0
        self._paused_at: Optional[float] = None
        self._in_fight = False            # a trainer click started a fight not yet won
        self._xp_fight: Optional[int] = None   # fight whose '+N XP' lines were already read
        self._recovered_esc = False       # recovery steps already tried in this unknown stretch
        self._recovered_click = False

    # --- control -----------------------------------------------------------------

    def _emit(self, kind: str, **data) -> None:
        """Tell the window/stats about something; a failing listener never hurts the loop."""
        if self.on_event is None:
            return
        try:
            self.on_event(kind, data)
        except Exception as e:
            try:
                self.log(f"event listener error ({kind}): {e!r}")
            except Exception:
                pass

    def stop(self, reason: str) -> None:
        """Stop the bot; safe to call from another thread (e.g. a hotkey handler)."""
        if self.running:
            self.stop_reason = reason
            self.running = False
            self._in_fight = False
            ev = self._stop_event
            if ev is not None:
                ev.set()
            self.log(f"stopped: {reason}")
            self._emit("stopped", reason=reason)

    def pause(self) -> None:
        """Hold the loop: no screenshots, clicks or OCR until resume(). Thread-safe."""
        if self.running and not self.paused:
            self._paused_at = self.clock()
            self.paused = True
            self.log("paused")
            self._emit("paused")

    def resume(self) -> None:
        """Carry on after pause(). Timers that measure 'nothing happened' start afresh."""
        if not self.paused:
            return
        now = self.clock()
        if self._paused_at is not None:
            held = max(0.0, now - self._paused_at)
            # Paused time counts toward neither the session limit nor the next break.
            if self._session_start is not None:
                self._session_start += held
            if self._play_start is not None:
                self._play_start += held
        self._paused_at = None
        self._unknown_since = None
        self._recovered_esc = self._recovered_click = False
        if self.watchdog is not None:
            self.watchdog.reset()
        self._ow_since, self._ow_frames = None, 0
        self._stuck_state, self._stuck_clicks = None, 0
        self._move_misses = 0
        self._prev_center = None
        self._last_click.clear()
        self._trainer_clicks, self._last_trainer_click = 0, None
        self._last_qualifying = None
        self.paused = False
        self.log("resumed")
        self._emit("resumed")

    def toggle_pause(self) -> bool:
        """Pause if running, resume if paused; returns the new paused flag."""
        if self.paused:
            self.resume()
        else:
            self.pause()
        return self.paused

    def _should_stop(self) -> bool:
        ev = self._stop_event
        return not self.running or (ev is not None and ev.is_set())

    def _sleep(self, seconds: float) -> None:
        """Sleep, abandoning the rest within SLEEP_CHUNK_S once a stop is requested."""
        if seconds <= CHUNKED_ABOVE_S:
            if seconds > 0 and not self._should_stop():
                self.sleep(seconds)
            return
        left = seconds
        while left > 1e-9 and not self._should_stop():
            chunk = min(SLEEP_CHUNK_S, left)
            self.sleep(chunk)
            left -= chunk

    def _halt(self, reason: str) -> None:
        self.stop(reason)
        try:
            self.alert()
        except Exception:
            pass

    def run(self, stop_event=None) -> Optional[str]:
        self._stop_event = stop_event
        while self.running:
            if stop_event is not None and stop_event.is_set():
                self.stop("stopped by user")
                break
            self.step()
            self._sleep(self.config.poll_s)
        return self.stop_reason

    def step(self) -> str:
        """One observe/act cycle; returns an action label such as 'click:text'."""
        if self._should_stop():
            self.stop("stopped by user")
            return "stop:stopped"
        if self.paused:
            return "wait:paused"
        try:
            label = self._step()
        except Exception as e:  # never let one bad frame kill the loop
            self._errors += 1
            self.log(f"error ({self._errors}/{MAX_ERRORS}): {e!r}")
            if self._errors >= MAX_ERRORS:
                self._halt(f"{MAX_ERRORS} consecutive errors (last: {e!r})")
                return "stop:errors"
            return f"error:{type(e).__name__}"
        self._errors = 0
        return label

    # --- one cycle ---------------------------------------------------------------

    def _step(self) -> str:
        now = self.clock()
        if self._session_start is None:
            self._session_start = self._play_start = now
        screen = self._screen = self.grab()
        self._screen_wh = (screen.shape[1], screen.shape[0])
        state, match = self.classify(screen, self.templates)
        # for the window's live view (read from another thread; plain reference swaps)
        self.last_screen, self.last_state, self.last_match = screen, state, match

        if state is not self._state:
            self.log(f"state: {state.value}")
            self._state = state
            self._emit("state", state=state.value)

        if self.watchdog is not None:
            reason = self.watchdog.check(screen, now, self.paused, unknown=state is State.UNKNOWN)
            if reason:
                self._emit("watchdog", reason=reason, screen=screen)
                self._halt(f"watchdog: {reason}")
                return "stop:watchdog"

        if state is State.UNKNOWN:
            if self._unknown_since is None:
                self._unknown_since = now
            else:
                waited = now - self._unknown_since
                timeout = self.config.unknown_timeout_s
                if waited > timeout:
                    self._halt(f"screen unrecognised for over {timeout:g} s")
                    return "stop:unrecognised"
                label = self._recover(waited, timeout)
                if label:
                    return label
        else:
            self._unknown_since = None
            self._recovered_esc = self._recovered_click = False

        if state not in (State.OVERWORLD, State.UNKNOWN):
            if self._last_trainer_point is not None:
                self._learn_spot(self._last_trainer_point)
                if not self._in_fight:
                    self._in_fight = True
                    self.fights_started += 1
                    self.log(f"fight {self.fights_started} started")
                    self._emit("fight_started", fight=self.fights_started)
            self._trainer_clicks = 0          # the trainer answered (or a battle is on)
            self._last_trainer_click = None
            self._last_trainer_point = None

        if state is State.OVERWORLD:
            if self._ow_since is None:
                self._ow_since, self._ow_frames = now, 0
            self._ow_frames += 1
        else:
            self._ow_since, self._ow_frames = None, 0

        if state is not self._stuck_state:      # anything else showed up: clicks worked
            self._stuck_state, self._stuck_clicks = None, 0
        if state is not State.MOVE_LIST:
            self._move_misses = 0

        label = self._act(state, match, now)
        # OCR after acting, so clicks use positions from a fresh screenshot.
        if state not in NO_OCR and self.running:
            self._maybe_ocr(screen, now)
        return label

    def _act(self, state: State, match, now: float) -> str:
        prev = self._prev_center
        center = match.center if match is not None else None
        self._prev_center = (state, center)

        if state is State.EVOLVING:
            return "wait:evolving"
        if state is State.IN_BATTLE:
            return "wait:in_battle"
        if state is State.UNKNOWN:
            return "wait:unknown"
        if state is State.OVERWORLD:
            return self._overworld(match, now)
        if state is State.MOVE_LIST and match is not None:
            return self._move_list(match, prev, now)
        if match is None:
            return "wait:nomatch"
        if state in NEEDS_STABLE:
            if not (prev and prev[0] is state and prev[1] is not None
                    and abs(prev[1][0] - center[0]) <= STABLE_PX
                    and abs(prev[1][1] - center[1]) <= STABLE_PX):
                return "wait:unstable"
        return self._click(state, match, now)

    def _recover(self, waited: float, timeout: float) -> Optional[str]:
        """Unrecognised screen: try Esc once (a game menu), then one click on an empty
        spot near the top (a waiting text box), before the unknown timeout stops the bot."""
        if self._should_stop():
            return None
        if not self._recovered_esc and waited >= timeout * 0.5:
            self._recovered_esc = True
            key = getattr(self.mouse, "key", None)
            if key is not None:
                self.log("screen unrecognised: pressing Esc once")
                key("esc")
                self._emit("recover", action="esc")
                return "recover:esc"
        if not self._recovered_click and waited >= timeout * 0.75 and self._screen_wh:
            self._recovered_click = True
            w, h = self._screen_wh
            self.log("screen still unrecognised: clicking an empty spot once")
            x, y = int(w * 0.5), int(h * 0.12)
            self.mouse.click(x, y)
            self._emit("recover", action="click", x=x, y=y)
            return "recover:click"
        return None

    def _move_list(self, cancel: Match, prev, now: float) -> str:
        """Find the chosen move around the Cancel button; click it once both hold still."""
        target = moves.find_move(self._screen, cancel, self.config.move_name, self.templates_dir)
        still = (prev is not None and prev[0] is State.MOVE_LIST and prev[1] is not None
                 and _near(prev[1][0], cancel.center))
        self._prev_center = (State.MOVE_LIST, (cancel.center,
                                               target.center if target is not None else None))
        if target is None:
            if still:
                self._move_misses += 1
                if self._move_misses >= MOVE_MISSES:
                    self._halt(f"can't find the move '{self.config.move_name}' on the move list")
                    return "stop:no_move"
            return "wait:no_move"
        self._move_misses = 0
        if not (still and prev[1][1] is not None and _near(prev[1][1], target.center)):
            return "wait:unstable"
        return self._click(State.MOVE_LIST, target, now)

    def _label(self, state: State) -> str:
        if state is State.MOVE_LIST:
            return moves.slug(self.config.move_name) or "move"
        return CLICK_LABELS[state]

    def _click(self, state: State, match, now: float) -> str:
        last = self._last_click.get(state)
        if last is not None and now - last < CLICK_COOLDOWN_S:
            return "wait:cooldown"
        counted = state is not State.OVERWORLD   # trainer clicks have their own limit
        if counted and self._stuck_state is state and self._stuck_clicks >= STUCK_CLICKS - 1:
            self._halt(f"clicked {self._label(state)} {STUCK_CLICKS} times with no effect")
            return "stop:stuck"
        if self.config.human:
            x, y = jitter_point(match, self.rng)
        else:
            x, y = match.center
        if self._should_stop():  # a stop may have landed during grab/classify/OCR
            self.stop("stopped by user")
            return "stop:stopped"
        self.mouse.click(x, y)
        self._last_click[state] = now
        self._emit("click", label=self._label(state), x=int(x), y=int(y))
        if state is State.OVERWORLD:
            self._last_trainer_point = (x, y)
        elif self._stuck_state is state:
            self._stuck_clicks += 1
        else:
            self._stuck_state, self._stuck_clicks = state, 1
        if self.config.human:
            self._sleep(human_delay(self.rng))
        return f"click:{self._label(state)}"

    def _overworld(self, match, now: float) -> str:
        if now - self._ow_since < OVERWORLD_SETTLE_S or self._ow_frames < OVERWORLD_FRAMES:
            return "wait:overworld"
        if self._in_fight:   # back in the overworld after a fight the bot started: a win
            self._in_fight = False
            self.fights_won += 1
            self.log(f"fight {self.fights_started} won ({self.fights_won} this session)")
            self._emit("fight_won", fight=self.fights_started)
        cfg = self.config
        if self.target_hit:
            self._halt("target reached")
            return "stop:target"
        if cfg.session_minutes > 0 and now - self._session_start >= cfg.session_minutes * 60:
            self._halt("session time up")
            return "stop:session"
        if cfg.break_every_min > 0 and now - self._play_start >= cfg.break_every_min * 60:
            return self._take_break()
        if self._last_trainer_click is not None and now - self._last_trainer_click < TRAINER_RETRY_S:
            return "wait:trainer"
        targets = self._trainer_targets(match)
        if not targets:
            self._halt("trainer spot not set: press 'Set trainer spot' and click the trainer")
            return "stop:no_spot"
        if self._trainer_clicks >= len(targets):
            self._halt(f"trainer not responding after {len(targets)} clicks around his spot: "
                       "press 'Set trainer spot' and click him again")
            return "stop:trainer"
        x, y = targets[self._trainer_clicks]
        half = SPOT_BOX_PX // 2
        label = self._click(State.OVERWORLD, Match(x - half, y - half, SPOT_BOX_PX,
                                                  SPOT_BOX_PX, 1.0, 1.0), now)
        if label.startswith("click:"):
            self._trainer_clicks += 1
            self._last_trainer_click = now
        return label

    def _trainer_targets(self, match):
        """Points to try, in order: the matched trainer picture (if any), then the saved
        spot and small offsets around it."""
        points = []
        if match is not None:
            points.append(match.center)
        spot = self.config.trainer_spot
        if spot is not None and self._screen_wh is not None:
            w, h = self._screen_wh
            k = h / 1080.0
            sx, sy = spot[0] * w, spot[1] * h
            for dx, dy in SPOT_OFFSETS:
                x = min(w - 1, max(0, int(round(sx + dx * k))))
                y = min(h - 1, max(0, int(round(sy + dy * k))))
                points.append((x, y))
        return points

    def _learn_spot(self, point) -> None:
        """A click at `point` started a fight: aim there next time."""
        if self._screen_wh is None:
            return
        w, h = self._screen_wh
        new = (round(point[0] / w, 4), round(point[1] / h, 4))
        if new != self.config.trainer_spot:
            self.config.trainer_spot = new
            self.log(f"trainer spot updated to {new[0]:.3f}, {new[1]:.3f}")

    def _take_break(self) -> str:
        lo, hi = self.config.break_len_min
        seconds = self.rng.uniform(lo, hi) * 60
        self.log(f"break: {seconds / 60:.1f} min")
        self._sleep(seconds)
        if self._should_stop():
            self.stop("stopped by user")
            return "break"
        self._play_start = self.clock()
        self._ow_since, self._ow_frames = None, 0   # look at the screen afresh
        self._prev_center = None
        self._trainer_clicks, self._last_trainer_click = 0, None
        self._last_trainer_point = None
        return "break"

    def _maybe_xp(self, screen) -> None:
        """The XP panel is up: read its '+N XP' lines once per fight."""
        if self.xp_ocr is None or not self._in_fight or self._xp_fight == self.fights_started:
            return
        try:
            xp = list(self.xp_ocr(screen))
        except Exception as e:
            self.log(f"xp ocr error: {e!r}")
            return
        if xp:
            self._xp_fight = self.fights_started
            self.log(f"xp: +{sum(xp)}")
            self._emit("xp", fight=self.fights_started, xp=xp)

    def _maybe_ocr(self, screen, now: float) -> None:
        if self._last_ocr is not None and now - self._last_ocr < OCR_EVERY_S:
            return
        self._last_ocr = now
        try:
            levels = list(self.ocr(screen))
        except Exception as e:
            self.log(f"ocr error: {e!r}")
            return
        if not levels:  # no XP panel on screen: not a reading
            return
        self.levels = levels
        self.log("levels: " + " ".join(str(lv) for lv in levels))
        self._emit("levels", levels=list(levels))
        self._maybe_xp(screen)
        if target_reached(levels, self.config.party_size, self.config.target_level):
            if self._last_qualifying is not None and now - self._last_qualifying >= OCR_EVERY_S:
                if not self.target_hit:
                    self.log("target level reached by the whole party")
                self.target_hit = True
            elif self._last_qualifying is None:
                self._last_qualifying = now
        else:
            self._last_qualifying = None
