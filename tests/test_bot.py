import json
import random
import threading
from pathlib import Path

import cv2
import numpy as np
import pytest

from loomian_bot import capture, moves
from loomian_bot.bot import Bot
from loomian_bot.config import Config
from loomian_bot.states import State, Templates, classify
from loomian_bot.vision import Match

FRAMES = Path(__file__).parent / "frames"
BLANK = np.zeros((10, 10, 3), np.uint8)
BIG = np.zeros((1080, 1920, 3), np.uint8)
FULL7 = [55] * 7


def frame(name):
    img = cv2.imread(str(FRAMES / name))
    assert img is not None, name
    return img


def inside(pt, box):
    x, y = pt
    x0, y0, x1, y1 = box
    return x0 <= x <= x1 and y0 <= y <= y1


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class FakeMouse:
    def __init__(self, human=True):
        self.human = human
        self.clicks = []

    def click(self, x, y):
        self.clicks.append((x, y))


class Script:
    """Scripted classify: returns the current (state, match) pair."""

    def __init__(self, state=State.UNKNOWN, match=None):
        self.set(state, match)

    def set(self, state, match=None):
        self.value = (state, match)

    def __call__(self, screen, templates):
        return self.value


M = Match(100, 200, 40, 20, 0.95, 1.0)
TRAINER = Match(1100, 400, 60, 150, 0.9, 1.0)


def make_bot(classify_fn, grab=lambda: BLANK, ocr=lambda s: [], human=True, **cfg):
    clock = FakeClock()
    mouse = FakeMouse(human)
    alerts = []
    logs = []
    bot = Bot(grab, mouse, None, Config(human=human, **cfg), clock=clock, sleep=clock.sleep,
              ocr=ocr, classify=classify_fn, alert=lambda: alerts.append(1),
              log=logs.append, rng=random.Random(1))
    bot.fake_clock, bot.fake_mouse, bot.alerts, bot.logs = clock, mouse, alerts, logs
    return bot


def steps(bot, n, dt=0.3):
    out = []
    for _ in range(n):
        out.append(bot.step())
        bot.fake_clock.t += dt
    return out


# --- real frames + real classify -------------------------------------------------

@pytest.fixture(scope="module")
def templates():
    return Templates.load()


def test_reassign_real_frame_clicks_no(templates):
    img = frame("reassign.png")
    bot = Bot(lambda: img, FakeMouse(), templates, Config(), clock=FakeClock(),
              sleep=lambda s: None, ocr=lambda s: [], alert=lambda: None,
              log=lambda m: None, rng=random.Random(3))
    assert bot.step() == "click:reassign_no"
    assert len(bot.mouse.clicks) == 1
    assert inside(bot.mouse.clicks[0], (1345, 510, 1618, 603))


def test_unstable_move_list_waits_then_clicks_real_frame(templates):
    img = frame("move_list.png")
    calls = {"n": 0}

    def cls(screen, t):
        state, m = classify(screen, t)
        calls["n"] += 1
        if calls["n"] == 1:  # first frame: buttons still sliding in, 10 px to the right
            m = Match(m.x + 10, m.y, m.w, m.h, m.score, m.scale)
        return state, m

    clock = FakeClock()
    mouse = FakeMouse()
    bot = Bot(lambda: img, mouse, templates, Config(), clock=clock, sleep=clock.sleep,
              ocr=lambda s: [], classify=cls, alert=lambda: None, log=lambda m: None,
              rng=random.Random(4))
    assert bot.step() == "wait:unstable"
    clock.t += 0.3
    assert bot.step() == "wait:unstable"   # moved > 3 px since previous frame
    clock.t += 0.3
    assert bot.step() == "click:mega_punch"
    assert len(mouse.clicks) == 1
    assert inside(mouse.clicks[0], (1410, 680, 1870, 790))


# --- move by name ----------------------------------------------------------------

CANCEL_M = Match(1090, 878, 315, 84, 1.0, 1.0)
MOVE_BOX = Match(1484, 688, 325, 46, 0.95, 1.0)


def fake_find(result, calls=None):
    def find(screen, cancel, name, templates_dir):
        if calls is not None:
            calls.append((cancel, name, templates_dir))
        return result
    return find


def test_bot_stops_when_move_not_found(monkeypatch):
    monkeypatch.setattr(moves, "find_move", fake_find(None))
    bot = make_bot(Script(State.MOVE_LIST, CANCEL_M), move_name="Hyper Beam")
    out = steps(bot, 4)
    assert out[0] == "wait:no_move"        # first frame: list not known to be still yet
    assert bot.running is False
    assert "Hyper Beam" in bot.stop_reason
    assert bot.stop_reason == "can't find the move 'Hyper Beam' on the move list"
    assert bot.alerts == [1]
    assert bot.fake_mouse.clicks == []


def test_move_misses_reset_when_move_found(monkeypatch):
    results = iter([None, None, MOVE_BOX, None, None, MOVE_BOX, MOVE_BOX])
    monkeypatch.setattr(moves, "find_move", lambda *a: next(results))
    bot = make_bot(Script(State.MOVE_LIST, CANCEL_M))
    steps(bot, 7, dt=2.0)
    assert bot.running


def test_move_list_clicks_target_from_find_move(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(moves, "find_move", fake_find(MOVE_BOX, calls))
    s = Script(State.MOVE_LIST, CANCEL_M)
    clock = FakeClock()
    mouse = FakeMouse()
    bot = Bot(lambda: BIG, mouse, None, Config(move_name="Sharpen", human=False), clock=clock,
              sleep=clock.sleep, ocr=lambda s: [], classify=s, alert=lambda: None,
              log=lambda m: None, templates_dir=tmp_path)
    assert bot.step() == "wait:unstable"
    clock.t += 0.3
    assert bot.step() == "click:sharpen"
    assert mouse.clicks == [MOVE_BOX.center]
    assert calls[0] == (CANCEL_M, "Sharpen", tmp_path)


def test_bot_templates_dir_defaults_to_bundled():
    from loomian_bot.states import DEFAULT_TEMPLATE_DIR
    bot = make_bot(Script())
    assert bot.templates_dir == DEFAULT_TEMPLATE_DIR


def test_move_list_waits_while_target_moves(monkeypatch):
    targets = iter([MOVE_BOX, Match(MOVE_BOX.x + 10, MOVE_BOX.y, 325, 46, 0.95, 1.0),
                    MOVE_BOX, MOVE_BOX])
    monkeypatch.setattr(moves, "find_move", lambda *a: next(targets))
    bot = make_bot(Script(State.MOVE_LIST, CANCEL_M))
    assert steps(bot, 4) == ["wait:unstable", "wait:unstable", "wait:unstable",
                             "click:mega_punch"]


def test_move_list_stuck_clicks_name_the_move(monkeypatch):
    monkeypatch.setattr(moves, "find_move", fake_find(MOVE_BOX))
    bot = make_bot(Script(State.MOVE_LIST, CANCEL_M), move_name="Dark Surge")
    steps(bot, 40, dt=2.0)
    assert bot.running is False
    assert "dark_surge" in bot.stop_reason and "no effect" in bot.stop_reason


# --- scripted classify -----------------------------------------------------------

def test_evolving_never_clicks():
    bot = make_bot(Script(State.EVOLVING))
    assert set(steps(bot, 20)) == {"wait:evolving"}
    assert bot.fake_mouse.clicks == []
    assert bot.running


def test_in_battle_waits():
    bot = make_bot(Script(State.IN_BATTLE, M))
    assert set(steps(bot, 5)) == {"wait:in_battle"}
    assert bot.fake_mouse.clicks == []


def test_unknown_for_26s_stops_unrecognised():
    bot = make_bot(Script(State.UNKNOWN))
    steps(bot, 53, dt=0.5)  # 26.5 fake seconds
    assert bot.running is False
    assert "unrecognised" in bot.stop_reason
    assert bot.alerts
    assert bot.fake_mouse.clicks == [(5, 1)]   # only the one recovery click (top middle)


def test_unknown_timer_resets_on_recognised_state():
    s = Script(State.UNKNOWN)
    bot = make_bot(s)
    steps(bot, 40, dt=0.5)          # 20 s unknown
    s.set(State.IN_BATTLE, M)
    steps(bot, 1)
    s.set(State.UNKNOWN)
    steps(bot, 40, dt=0.5)          # another 20 s
    assert bot.running


def test_rematch_clicks_yes():
    bot = make_bot(Script(State.REMATCH, M))
    assert bot.step() == "click:rematch_yes"
    assert len(bot.fake_mouse.clicks) == 1
    assert inside(bot.fake_mouse.clicks[0], (M.x, M.y, M.x + M.w, M.y + M.h))


def test_switch_prompt_clicks_no_fast_mode_center():
    bot = make_bot(Script(State.SWITCH_PROMPT, M), human=False)
    assert bot.step() == "click:switch_no"
    assert bot.fake_mouse.clicks == [M.center]


def test_text_cooldown_prevents_double_click():
    bot = make_bot(Script(State.TEXT, M), human=False)
    assert bot.step() == "click:text"
    bot.fake_clock.t += 0.5
    assert bot.step() == "wait:cooldown"
    bot.fake_clock.t += 0.8           # 1.3 s after the first click
    assert bot.step() == "click:text"
    assert len(bot.fake_mouse.clicks) == 2


def test_battle_menu_needs_stable_position():
    s = Script(State.BATTLE_MENU, M)
    bot = make_bot(s, human=False)
    assert bot.step() == "wait:unstable"
    bot.fake_clock.t += 0.3
    s.set(State.BATTLE_MENU, Match(M.x + 2, M.y + 2, M.w, M.h, M.score, M.scale))
    assert bot.step() == "click:fight"   # within 3 px


def test_overworld_one_frame_no_trainer_click():
    s = Script(State.OVERWORLD, TRAINER)
    bot = make_bot(s)
    steps(bot, 1)
    s.set(State.TEXT, M)
    steps(bot, 1)
    s.set(State.OVERWORLD, TRAINER)
    steps(bot, 1)
    s.set(State.IN_BATTLE, M)
    steps(bot, 1)
    assert not any(inside(c, (1100, 400, 1160, 550)) for c in bot.fake_mouse.clicks)


def test_overworld_long_frames_not_enough_before_1_5s():
    bot = make_bot(Script(State.OVERWORLD, TRAINER))
    assert steps(bot, 5, dt=0.3) == ["wait:overworld"] * 5   # t = 0 .. 1.2
    assert bot.fake_mouse.clicks == []


def test_overworld_stable_clicks_trainer():
    bot = make_bot(Script(State.OVERWORLD, TRAINER))
    out = steps(bot, 6, dt=0.3)   # t = 0 .. 1.5
    assert out[-1] == "click:trainer"
    assert len(bot.fake_mouse.clicks) == 1
    assert inside(bot.fake_mouse.clicks[0], (1100, 400, 1160, 550))


def test_overworld_slow_frames_need_three():
    bot = make_bot(Script(State.OVERWORLD, TRAINER))
    assert steps(bot, 2, dt=2.0) == ["wait:overworld"] * 2   # 2 frames, 2 s
    assert bot.step() == "click:trainer"


def test_matched_trainer_unanswered_without_spot_stops():
    bot = make_bot(Script(State.OVERWORLD, TRAINER), human=False)
    out = steps(bot, 40, dt=0.3)
    assert out.count("click:trainer") == 1
    assert bot.running is False
    assert bot.stop_reason.startswith("trainer not responding")
    assert bot.alerts


def test_no_spot_and_no_match_stops_with_hint():
    bot = make_bot(Script(State.OVERWORLD, None), human=False)
    steps(bot, 10, dt=0.3)
    assert bot.running is False
    assert "Set trainer spot" in bot.stop_reason
    assert bot.fake_mouse.clicks == []


def test_spot_clicks_spiral_then_stop():
    from loomian_bot.bot import SPOT_OFFSETS
    bot = make_bot(Script(State.OVERWORLD, None), human=False, trainer_spot=(0.5, 0.5), grab=lambda: BIG)
    out = steps(bot, 400, dt=0.3)
    h, w = BIG.shape[:2]
    k = h / 1080
    expected = [(round(w * 0.5 + dx * k), round(h * 0.5 + dy * k)) for dx, dy in SPOT_OFFSETS]
    assert bot.fake_mouse.clicks == expected
    assert bot.running is False and bot.stop_reason.startswith("trainer not responding")


def test_spot_click_that_starts_fight_is_learned():
    s = Script(State.OVERWORLD, None)
    bot = make_bot(s, human=False, trainer_spot=(0.5, 0.5), grab=lambda: BIG)
    steps(bot, 6, dt=0.3)                 # first click at the spot itself
    steps(bot, 14, dt=0.3)                # 4.2 s later: second try, 35 px higher
    assert len(bot.fake_mouse.clicks) == 2
    x, y = bot.fake_mouse.clicks[-1]
    s.set(State.TEXT, M)                  # that one worked
    steps(bot, 1)
    h, w = BIG.shape[:2]
    assert bot.config.trainer_spot == (round(x / w, 4), round(y / h, 4))
    s.set(State.OVERWORLD, None)
    steps(bot, 7, dt=0.3)
    assert bot.fake_mouse.clicks[-1] == (x, y)   # next fight starts from the learned spot


def test_trainer_clicks_not_counted_as_stuck():
    from loomian_bot.bot import SPOT_OFFSETS
    bot = make_bot(Script(State.OVERWORLD, None), human=False, trainer_spot=(0.5, 0.5), grab=lambda: BIG)
    steps(bot, 200, dt=0.3)
    assert len(bot.fake_mouse.clicks) > 6
    assert "no effect" not in (bot.stop_reason or "")


def test_trainer_counter_resets_on_other_state():
    s = Script(State.OVERWORLD, None)
    bot = make_bot(s, human=False, trainer_spot=(0.5, 0.5), grab=lambda: BIG)
    steps(bot, 40, dt=0.3)          # 12 s: clicks at 1.5, 5.7, 9.9
    assert len(bot.fake_mouse.clicks) == 3
    s.set(State.TEXT, M)            # the trainer finally answered
    steps(bot, 1)
    s.set(State.OVERWORLD, TRAINER)
    steps(bot, 30, dt=0.3)
    assert bot.running


def test_target_hit_then_overworld_stops_without_click():
    s = Script(State.IN_BATTLE, M)
    bot = make_bot(s, ocr=lambda scr: list(FULL7))
    steps(bot, 1, dt=2.5)
    steps(bot, 1, dt=0.3)           # second qualifying reading 2.5 s later
    assert bot.target_hit
    s.set(State.OVERWORLD, TRAINER)
    steps(bot, 10)
    assert bot.running is False
    assert bot.stop_reason == "target reached"
    assert bot.fake_mouse.clicks == []
    assert bot.alerts
    assert any("levels: 55 55 55 55 55 55 55" in m for m in bot.logs)


def test_one_qualifying_reading_does_not_stop():
    readings = [list(FULL7)]
    s = Script(State.IN_BATTLE, M)
    bot = make_bot(s, ocr=lambda scr: readings.pop() if readings else [])
    steps(bot, 1, dt=2.5)
    s.set(State.OVERWORLD, TRAINER)
    out = steps(bot, 10)
    assert not bot.target_hit
    assert bot.running
    assert "click:trainer" in out


def test_non_qualifying_reading_breaks_streak():
    readings = [list(FULL7), [55] * 6 + [54], list(FULL7)]
    bot = make_bot(Script(State.IN_BATTLE, M), ocr=lambda scr: readings.pop(0) if readings else [])
    steps(bot, 3, dt=2.5)
    assert not bot.target_hit
    assert bot.levels == FULL7


def test_ocr_rate_limited_and_skipped_on_menus():
    n = {"ocr": 0}

    def ocr(scr):
        n["ocr"] += 1
        return []

    s = Script(State.IN_BATTLE, M)
    bot = make_bot(s, ocr=ocr)
    steps(bot, 10, dt=0.3)          # 3 s -> readings at t=0 and t=2.1
    assert n["ocr"] == 2
    s.set(State.MOVE_LIST, M)
    steps(bot, 10, dt=0.3)
    assert n["ocr"] == 2


def test_session_time_up_at_overworld():
    s = Script(State.IN_BATTLE, M)
    bot = make_bot(s, session_minutes=1)
    steps(bot, 1, dt=61)
    assert bot.running
    s.set(State.OVERWORLD, TRAINER)
    steps(bot, 10)
    assert bot.running is False
    assert bot.stop_reason == "session time up"
    assert bot.fake_mouse.clicks == []


def test_break_sleeps_then_continues():
    s = Script(State.IN_BATTLE, M)
    bot = make_bot(s, break_every_min=1, break_len_min=(1, 3))
    steps(bot, 1, dt=61)
    s.set(State.OVERWORLD, TRAINER)
    before = bot.fake_clock.t
    out = steps(bot, 10)
    assert "break" in out
    assert bot.fake_clock.t - before >= 60
    assert bot.running
    assert any("break" in m for m in bot.logs)


def test_five_grab_errors_stop():
    def grab():
        raise OSError("screen gone")

    bot = make_bot(Script(), grab=grab)
    out = steps(bot, 5)
    assert all(o.startswith("error") for o in out[:4])
    assert out[4] == "stop:errors"
    assert bot.running is False
    assert "error" in bot.stop_reason


def test_error_count_resets_after_success():
    fail = {"on": True}

    def grab():
        if fail["on"]:
            raise OSError("x")
        return BLANK

    bot = make_bot(Script(State.IN_BATTLE, M), grab=grab)
    steps(bot, 4)
    fail["on"] = False
    steps(bot, 1)
    fail["on"] = True
    steps(bot, 4)
    assert bot.running


def test_run_loops_until_stopped():
    bot = make_bot(Script(State.UNKNOWN), poll_s=0.5)
    bot.run(threading.Event())
    assert bot.running is False
    assert "unrecognised" in bot.stop_reason


def test_run_honours_stop_event():
    ev = threading.Event()
    ev.set()
    bot = make_bot(Script(State.IN_BATTLE, M))
    bot.run(ev)
    assert bot.running is False
    assert bot.fake_mouse.clicks == []


def test_stop_method_and_step_after_stop():
    bot = make_bot(Script(State.TEXT, M))
    bot.stop("user")
    assert bot.running is False and bot.stop_reason == "user"
    assert bot.step().startswith("stop")
    assert bot.fake_mouse.clicks == []


# --- config ------------------------------------------------------------------------

def test_config_defaults():
    c = Config()
    assert (c.party_size, c.target_level, c.unknown_timeout_s, c.human,
            c.session_minutes, c.break_every_min, tuple(c.break_len_min), c.poll_s) == (
        7, 55, 25, True, 0, 0, (1, 3), 0.3)


def test_config_move_name_default_and_roundtrip(tmp_path):
    assert Config().move_name == "Mega Punch"
    p = tmp_path / "cfg.json"
    Config(move_name="Dark Surge").save(p)
    assert Config.load(p).move_name == "Dark Surge"


@pytest.mark.parametrize("bad", ["", "   ", 5, None])
def test_config_bad_move_name_gives_default(tmp_path, bad):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({"move_name": bad}))
    assert Config.load(p).move_name == "Mega Punch"


def test_config_roundtrip(tmp_path):
    p = tmp_path / "cfg.json"
    c = Config(target_level=40, human=False, break_len_min=(2, 4))
    c.save(p)
    assert Config.load(p) == c


def test_config_missing_file_defaults(tmp_path):
    assert Config.load(tmp_path / "nope.json") == Config()


def test_config_ignores_unknown_keys(tmp_path):
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({"target_level": 60, "bogus": 1}))
    c = Config.load(p)
    assert c.target_level == 60 and c.party_size == 7


# --- capture -----------------------------------------------------------------------

def test_make_dpi_aware_never_raises():
    capture.make_dpi_aware()


class FakeShot:
    def __init__(self, w, h):
        self.arr = np.full((h, w, 4), (1, 2, 3, 255), np.uint8)

    def __array__(self, dtype=None, copy=None):
        return self.arr


class FakeSct:
    monitors = [{"left": -1920, "top": 0, "width": 3840, "height": 1080},
                {"left": 0, "top": 0, "width": 1920, "height": 1080},
                {"left": -1920, "top": 40, "width": 1920, "height": 1080}]

    def grab(self, mon):
        return FakeShot(mon["width"], mon["height"])

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def test_screen_grabber_offset_and_bgr():
    g = capture.ScreenGrabber(monitor=2, factory=FakeSct)
    assert g.offset == (-1920, 40)
    img = g.grab()
    assert img.shape == (1080, 1920, 3)
    assert tuple(img[0, 0]) == (1, 2, 3)
    assert img.flags["C_CONTIGUOUS"]


# --- stop latency (fix round 1) ------------------------------------------------------

def test_stop_from_classify_hook_prevents_click():
    holder = {}

    def cls(screen, t):
        holder["bot"].stop("user")      # e.g. F8 pressed while classify was running
        return State.TEXT, M

    bot = make_bot(cls)
    holder["bot"] = bot
    assert bot.step().startswith("stop")
    assert bot.fake_mouse.clicks == []


def test_stop_event_from_ocr_hook_prevents_next_click():
    ev = threading.Event()

    def ocr(scr):
        ev.set()
        return []

    bot = make_bot(Script(State.TEXT, M), ocr=ocr)
    bot._stop_event = ev                # as run(ev) would set it
    assert bot.step() == "click:text"   # act first, OCR afterwards
    bot.fake_clock.t += 2
    assert bot.step().startswith("stop")
    assert len(bot.fake_mouse.clicks) == 1
    assert bot.running is False


def test_ocr_runs_after_the_click_on_the_same_screenshot():
    shot = np.full((10, 10, 3), 7, np.uint8)
    seen = []
    holder = {}

    def ocr(scr):
        seen.append((scr is shot, len(holder["bot"].fake_mouse.clicks)))
        return []

    bot = make_bot(Script(State.TEXT, M), grab=lambda: shot, ocr=ocr)
    holder["bot"] = bot
    assert bot.step() == "click:text"
    assert seen == [(True, 1)]


def test_stop_during_human_delay_abandons_sleep(monkeypatch):
    import loomian_bot.bot as botmod
    monkeypatch.setattr(botmod, "human_delay", lambda rng, base=0.35: 3.0)
    slept = []
    holder = {}

    def sleep(s):
        slept.append(s)
        assert s <= 0.1 + 1e-9
        if len(slept) == 1:
            holder["bot"].stop("user")

    bot = Bot(lambda: BLANK, FakeMouse(), None, Config(), clock=FakeClock(), sleep=sleep,
              ocr=lambda s: [], classify=Script(State.TEXT, M), alert=lambda: None,
              log=lambda m: None, rng=random.Random(1))
    holder["bot"] = bot
    assert bot.step() == "click:text"
    assert sum(slept) <= 0.1 + 1e-9


def test_stop_method_during_break_ends_break():
    s = Script(State.IN_BATTLE, M)
    bot = make_bot(s, break_every_min=1, break_len_min=(1, 3))
    clock = bot.fake_clock
    steps(bot, 1, dt=61)
    s.set(State.OVERWORLD, TRAINER)
    start = {}

    def sleep(sec):
        assert sec <= 0.1 + 1e-9
        clock.t += sec
        start.setdefault("t", clock.t)
        if clock.t - start["t"] >= 5:
            bot.stop("user")            # not via the event

    bot.sleep = sleep
    out = steps(bot, 10)
    assert "break" in out
    assert bot.running is False
    assert clock.t - start["t"] < 6.5   # break abandoned, not 1-3 min


def test_run_poll_sleep_is_chunked():
    slept = []
    clock = FakeClock()

    def sleep(s):
        slept.append(s)
        clock.sleep(s)

    bot = Bot(lambda: BLANK, FakeMouse(), None, Config(poll_s=0.5), clock=clock, sleep=sleep,
              ocr=lambda s: [], classify=Script(State.UNKNOWN), alert=lambda: None,
              log=lambda m: None, rng=random.Random(1))
    bot.run(threading.Event())
    assert max(slept) <= 0.1 + 1e-9


# --- stuck clicks --------------------------------------------------------------------

def test_six_clicks_with_no_effect_stop():
    bot = make_bot(Script(State.TEXT, M), human=False)
    out = steps(bot, 6, dt=1.3)          # each step past the click cooldown
    assert out[:5] == ["click:text"] * 5
    assert out[5].startswith("stop")
    assert len(bot.fake_mouse.clicks) == 5
    assert bot.stop_reason == "clicked text 6 times with no effect"
    assert bot.alerts == [1]


def test_state_change_between_clicks_resets_stuck_count():
    s = Script(State.TEXT, M)
    bot = make_bot(s, human=False)
    for _ in range(20):
        s.set(State.TEXT, M)
        assert bot.step() == "click:text"
        bot.fake_clock.t += 1.3
        s.set(State.IN_BATTLE, M)
        assert bot.step() == "wait:in_battle"
        bot.fake_clock.t += 1.3
    assert bot.running and len(bot.fake_mouse.clicks) == 20


def test_unknown_between_clicks_resets_stuck_count():
    s = Script(State.TEXT, M)
    bot = make_bot(s, human=False)
    for _ in range(10):
        s.set(State.TEXT, M)
        assert bot.step() == "click:text"
        bot.fake_clock.t += 1.3
        s.set(State.UNKNOWN)
        bot.step()
        bot.fake_clock.t += 0.1
    assert bot.running


def test_cooldown_waits_do_not_count_as_clicks():
    bot = make_bot(Script(State.TEXT, M), human=False)
    out = steps(bot, 20, dt=0.3)          # 6 s: clicks only every >=1.2 s
    assert bot.running
    assert out.count("click:text") == 5


@pytest.mark.parametrize("has_new_api", [True, False])
def test_default_factory_handles_mss_9_and_10(monkeypatch, has_new_api):
    import sys
    import types
    fake = types.ModuleType("mss")
    fake.mss = object()
    if has_new_api:
        fake.MSS = object()
    monkeypatch.setitem(sys.modules, "mss", fake)
    assert capture._default_factory() is (fake.MSS if has_new_api else fake.mss)


def test_mastery_ok_clicked_once_stable():
    ok = Match(600, 540, 200, 55, 0.99, 1.0)
    s = Script(State.MASTERY, ok)
    bot = make_bot(s, human=False)
    assert bot.step() == "wait:unstable"          # first sight: panel may still be growing
    bot.fake_clock.t += 0.3
    assert bot.step() == "click:mastery_ok"
    assert bot.fake_mouse.clicks == [ok.center]


def test_mastery_without_ok_waits():
    bot = make_bot(Script(State.MASTERY, None), human=False)
    assert steps(bot, 3) == ["wait:nomatch"] * 3
    assert bot.fake_mouse.clicks == []
