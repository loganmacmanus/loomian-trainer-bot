import numpy as np

from loomian_bot.human import Mouse
from loomian_bot.states import State
from loomian_bot.watchdog import Watchdog

from .test_bot import M, Script, make_bot, steps

GRAY = np.full((360, 640, 3), 100, np.uint8)


def wd(**kw):
    kw.setdefault("window_check", lambda: True)
    kw.setdefault("ocr_text", lambda s: "")
    return Watchdog(**kw)


def noisy(level):
    return np.full((360, 640, 3), level, np.uint8)


def test_freeze_detected_after_90s():
    w = wd()
    t = 0.0
    assert w.check(GRAY, t) is None
    while t < 89:
        t += 1
        assert w.check(GRAY, t) is None
    reason = w.check(GRAY, 90.0)
    assert reason and "90" in reason


def test_small_changes_reset_freeze():
    w = wd()
    for i in range(200):          # the screen changes a little every second
        assert w.check(noisy(100 + (i % 2) * 3), float(i)) is None


def test_tiny_noise_does_not_count_as_change():
    w = wd()
    rng = np.random.default_rng(0)
    reason = None
    for i in range(100):
        frame = np.clip(GRAY.astype(int) + rng.integers(-1, 2, GRAY.shape), 0, 255).astype(np.uint8)
        reason = reason or w.check(frame, float(i))
    assert reason is not None


def test_watchdog_ignores_paused_time():
    w = wd()
    w.check(GRAY, 0.0)
    for t in range(1, 300):
        assert w.check(GRAY, float(t), paused=True) is None
    assert w.check(GRAY, 300.0) is None       # first frame after the pause starts afresh
    assert w.check(GRAY, 350.0) is None


def test_missing_window_reason():
    open_ = {"v": True}
    w = wd(window_check=lambda: open_["v"])
    assert w.check(noisy(1), 0.0) is None
    open_["v"] = False
    assert w.check(noisy(50), 5.0) is None    # one miss is not enough
    reason = w.check(noisy(100), 10.0)
    assert reason and "Roblox window" in reason


def test_window_check_errors_are_ignored():
    def boom():
        raise OSError("no")
    w = wd(window_check=boom)
    for t in range(0, 60, 5):
        assert w.check(noisy(t), float(t)) is None


def test_disconnect_text_reason():
    calls = []

    def ocr(screen):
        calls.append(1)
        return "Disconnected\nLost connection to the game server (Error Code: 277)"
    w = wd(ocr_text=ocr)
    assert w.check(noisy(10), 0.0, unknown=False) is None   # only checked on unknown frames
    assert calls == []
    reason = w.check(noisy(20), 1.0, unknown=True)
    assert reason and "disconnect" in reason.lower()


def test_disconnect_ocr_throttled():
    calls = []
    w = wd(ocr_text=lambda s: calls.append(1) or "")
    for t in range(25):
        w.check(noisy(t), float(t), unknown=True)
    assert len(calls) == 3      # t = 0, 10, 20


# --- bot integration ---------------------------------------------------------------

class KeyMouse:
    def __init__(self):
        self.clicks, self.keys = [], []

    def click(self, x, y):
        self.clicks.append((x, y))

    def key(self, name):
        self.keys.append(name)


def test_recovery_esc_then_click_then_halt():
    bot = make_bot(Script(State.UNKNOWN))
    bot.mouse = KeyMouse()
    out = steps(bot, 60, dt=0.5)              # 30 fake seconds; timeout is 25
    assert bot.mouse.keys == ["esc"]
    assert bot.mouse.clicks == [(5, 1)]
    assert out.index("recover:esc") < out.index("recover:click") < out.index("stop:unrecognised")
    assert bot.running is False and "unrecognised" in bot.stop_reason


def test_recovery_resets_after_recognised_screen():
    s = Script(State.UNKNOWN)
    bot = make_bot(s)
    bot.mouse = KeyMouse()
    steps(bot, 30, dt=0.5)                    # 15 s: Esc + nothing else yet
    s.set(State.IN_BATTLE, M)
    steps(bot, 2)
    s.set(State.UNKNOWN)
    steps(bot, 30, dt=0.5)
    assert bot.mouse.keys == ["esc", "esc"]   # a new unknown stretch may try again


def test_recovery_never_during_evolving():
    bot = make_bot(Script(State.EVOLVING))
    bot.mouse = KeyMouse()
    steps(bot, 200, dt=0.5)
    assert bot.mouse.keys == [] and bot.mouse.clicks == []
    assert bot.running


def test_bot_halts_on_watchdog_reason():
    events = []
    bot = make_bot(Script(State.IN_BATTLE, M))
    bot.on_event = lambda k, d: events.append((k, d))
    bot.watchdog = wd(freeze_s=10)
    out = steps(bot, 40, dt=0.5)
    assert "stop:watchdog" in out
    assert bot.stop_reason.startswith("watchdog: the screen hasn't changed")
    assert [k for k, _ in events].count("watchdog") == 1
    assert bot.alerts == [1]


def test_bot_resume_resets_watchdog():
    bot = make_bot(Script(State.IN_BATTLE, M))
    bot.watchdog = wd(freeze_s=10)
    steps(bot, 10, dt=0.5)
    bot.pause()
    bot.fake_clock.t += 600
    bot.resume()
    steps(bot, 10, dt=0.5)
    assert bot.running


def test_mouse_key_uses_backend_press():
    class Backend:
        def __init__(self):
            self.pressed = []

        def press(self, name):
            self.pressed.append(name)

    b = Backend()
    m = Mouse(human=False, backend=b, sleep=lambda s: None)
    assert m.key("esc") is True and b.pressed == ["esc"]
    stopped = Mouse(human=False, backend=b, sleep=lambda s: None, should_stop=lambda: True)
    assert stopped.key("esc") is False and b.pressed == ["esc"]
