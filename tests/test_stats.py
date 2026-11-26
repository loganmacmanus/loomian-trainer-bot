"""Pause/resume, bot events and SessionStats (plan Task 2)."""
from pathlib import Path

import cv2
import pytest

from loomian_bot.levels import ocr_available, parse_xp, read_xp
from loomian_bot.states import State
from loomian_bot.stats import SessionStats
from loomian_bot.vision import Match

from .test_bot import FULL7, M, Script, make_bot, steps

FRAMES = Path(__file__).parent / "frames"
CANCEL_M = Match(1090, 878, 315, 84, 1.0, 1.0)


def events_bot(script, **kw):
    events = []
    bot = make_bot(script, **kw)
    bot.on_event = lambda kind, data: events.append((kind, data))
    bot.events = events
    return bot


def kinds(bot):
    return [k for k, _ in bot.events]


# --- pause / resume ---------------------------------------------------------------

def test_pause_returns_wait():
    grabs = []
    bot = make_bot(Script(State.TEXT, M), grab=lambda: grabs.append(1) or __import__(
        "numpy").zeros((10, 10, 3), "uint8"))
    bot.pause()
    assert bot.paused
    assert steps(bot, 5) == ["wait:paused"] * 5
    assert grabs == [] and bot.fake_mouse.clicks == []


def test_pause_freezes_timers():
    bot = make_bot(Script(State.UNKNOWN))
    bot.step()                       # unknown timer starts
    bot.pause()
    steps(bot, 200, dt=0.3)          # 60 fake seconds paused
    bot.resume()
    out = steps(bot, 10, dt=0.3)     # 3 more seconds of UNKNOWN: still far from 25 s
    assert bot.running and "stop:unrecognised" not in out
    assert bot.fake_mouse.clicks == []


def test_pause_does_not_count_toward_session_limit():
    s = Script(State.UNKNOWN)
    bot = make_bot(s, session_minutes=1)
    bot.step()
    bot.pause()
    bot.fake_clock.t += 120          # 2 minutes paused
    bot.resume()
    s.set(State.OVERWORLD, None)
    bot.config.trainer_spot = (0.5, 0.5)
    out = steps(bot, 8)
    assert bot.running and any(o.startswith("click:trainer") for o in out)


def test_resume_resets_stuck_count():
    bot = make_bot(Script(State.TEXT, M))
    assert steps(bot, 5, dt=2.0) == ["click:text"] * 5   # 5 clicks with no change
    bot.pause()
    bot.resume()
    steps(bot, 4, dt=2.0)
    assert bot.running


def test_pause_resume_events_and_toggle():
    bot = events_bot(Script())
    assert bot.toggle_pause() is True
    assert bot.toggle_pause() is False
    assert kinds(bot) == ["paused", "resumed"]


def test_pause_after_stop_is_ignored():
    bot = make_bot(Script())
    bot.stop("x")
    bot.pause()
    assert not bot.paused


def test_stop_while_paused():
    bot = events_bot(Script())
    bot.pause()
    bot.stop("stopped by user")
    assert bot.step() == "stop:stopped"
    assert ("stopped", {"reason": "stopped by user"}) in bot.events


# --- fights ------------------------------------------------------------------------

def run_fight(bot, s, xp_screen_levels=True):
    """Overworld -> trainer click -> battle (XP panel) -> overworld."""
    if bot._last_trainer_point is None:     # not already clicked at the end of the last fight
        s.set(State.OVERWORLD, None)
        out = steps(bot, 8)
        assert any(o.startswith("click:trainer") for o in out), out
    s.set(State.IN_BATTLE, M)
    steps(bot, 3, dt=2.5)
    s.set(State.OVERWORLD, None)
    steps(bot, 6)


def test_fight_counted_once():
    s = Script()
    bot = events_bot(s, trainer_spot=(0.5, 0.5))
    run_fight(bot, s)
    assert kinds(bot).count("fight_started") == 1
    assert kinds(bot).count("fight_won") == 1
    assert bot.fights_won == 1
    run_fight(bot, s)
    assert bot.fights_won == 2
    assert [d["fight"] for k, d in bot.events if k == "fight_won"] == [1, 2]


def test_no_fight_won_without_a_started_fight():
    s = Script(State.IN_BATTLE, M)
    bot = events_bot(s, trainer_spot=(0.5, 0.5))
    steps(bot, 3)                    # started mid-battle: not the bot's fight
    s.set(State.OVERWORLD, None)
    steps(bot, 6)
    assert "fight_won" not in kinds(bot)


def test_stop_mid_fight_is_not_a_win():
    s = Script()
    bot = events_bot(s, trainer_spot=(0.5, 0.5))
    s.set(State.OVERWORLD, None)
    steps(bot, 8)
    s.set(State.IN_BATTLE, M)
    steps(bot, 2)
    bot.stop("stopped by user")
    assert "fight_won" not in kinds(bot)


def test_xp_read_once_per_fight():
    s = Script()
    xp_calls = []
    bot = events_bot(s, trainer_spot=(0.5, 0.5), ocr=lambda scr: [30] * 7)
    bot.xp_ocr = lambda scr: xp_calls.append(1) or [1045, 1045]
    run_fight(bot, s)
    xp = [d for k, d in bot.events if k == "xp"]
    assert xp == [{"fight": 1, "xp": [1045, 1045]}]
    assert len(xp_calls) == 1
    assert ("levels", {"levels": [30] * 7}) in bot.events


def test_click_and_state_events():
    bot = events_bot(Script(State.TEXT, M), human=False)
    bot.step()
    assert bot.events[0] == ("state", {"state": "text"})
    assert bot.events[1] == ("click", {"label": "text", "x": M.center[0], "y": M.center[1]})


def test_listener_errors_never_stop_the_bot():
    bot = make_bot(Script(State.TEXT, M))

    def boom(kind, data):
        raise RuntimeError("listener")
    bot.on_event = boom
    assert bot.step() == "click:text"
    assert bot.running


# --- XP OCR ------------------------------------------------------------------------

def test_parse_xp():
    assert parse_xp("LV31 +1045 XP\nLevel Up! +1,045 XP") == [1045, 1045]
    assert parse_xp("+10B7 XP\n+1087 KP\nLV 55") == [1087, 1087]
    assert parse_xp("no xp here") == []


@pytest.mark.skipif(not ocr_available(), reason="Tesseract not installed")
def test_read_xp_real_frames():
    assert read_xp(cv2.imread(str(FRAMES / "xp_panel.png"))) == [1045] * 5
    assert read_xp(cv2.imread(str(FRAMES / "overworld.png"))) == []


# --- SessionStats ------------------------------------------------------------------

def test_session_stats_rates():
    st = SessionStats(started_at=1000.0)
    for n in range(1, 7):
        st.apply("fight_won", {"fight": n}, 1000.0 + n * 300)
    assert st.fights == 6
    assert st.per_hour(st.fights, 1000.0 + 1800) == pytest.approx(12.0)


def test_session_stats_excludes_paused_time():
    st = SessionStats(started_at=0.0)
    st.apply("paused", {}, 600)
    st.apply("resumed", {}, 1200)
    st.apply("fight_won", {"fight": 1}, 1500)
    assert st.active_s(2400) == pytest.approx(1800)
    assert st.per_hour(1, 2400) == pytest.approx(2.0)


def test_session_stats_levels_and_xp():
    st = SessionStats(started_at=0.0)
    st.apply("levels", {"levels": [30, 31, 55]}, 1)
    st.apply("xp", {"fight": 1, "xp": [100, 100]}, 2)
    st.apply("xp", {"fight": 1, "xp": [100, 100]}, 3)     # same fight: once
    st.apply("fight_won", {"fight": 1}, 4)
    st.apply("fight_won", {"fight": 2}, 5)                # no XP read for fight 2
    st.apply("levels", {"levels": [32, 31, 55]}, 6)
    st.apply("stopped", {"reason": "target reached"}, 7)
    assert st.xp_gained == 200 and st.xp_unknown == 1
    assert st.levels_gained() == 2
    assert st.ended_at == 7 and st.stop_reason == "target reached"


def test_session_stats_late_xp_reading():
    st = SessionStats(started_at=0.0)
    st.apply("fight_won", {"fight": 1}, 1)
    assert st.xp_unknown == 1
    st.apply("xp", {"fight": 1, "xp": [50]}, 2)
    assert st.xp_unknown == 0 and st.xp_gained == 50


def test_per_hour_zero_at_start():
    assert SessionStats(started_at=0.0).per_hour(5, 10) == 0.0
