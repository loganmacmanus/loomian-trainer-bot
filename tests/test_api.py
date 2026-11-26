import base64
import sys
import time
from pathlib import Path

import numpy as np

from loomian_bot import paths
from loomian_bot.api import Api
from loomian_bot.bot import Bot
from loomian_bot.states import State
from loomian_bot.vision import Match

from .test_bot import FakeMouse, Script

ROOT = Path(__file__).resolve().parents[1]
SCREEN = np.full((1008, 1920, 3), 60, np.uint8)

STATE_KEYS = {"status", "stop_reason", "state", "fights", "levels", "runtime_s",
              "fights_per_hour", "xp_per_hour", "log", "thumb", "spot", "ocr_ok"}


class FakeNotifier:
    sent = []

    def __init__(self, url, log=print):
        self.url = url

    def notify(self, title, message, screenshot=None):
        FakeNotifier.sent.append((title, message, screenshot is not None))

    def test(self):
        return (bool(self.url), "fake")

    def flush(self, timeout=0):
        pass


def make_api(tmp_path, script=None, **kw):
    script = script or Script(State.IN_BATTLE, Match(100, 100, 50, 20, 0.9, 1.0))
    made = []

    def factory(config, templates_dir, monitor, log, on_event):
        bot = Bot(lambda: SCREEN, FakeMouse(), None, config, sleep=time.sleep,
                  ocr=lambda s: [], classify=script, alert=lambda: None, log=log,
                  on_event=on_event, xp_ocr=None)
        made.append(bot)
        return bot

    FakeNotifier.sent = []
    a = Api(data_dir=tmp_path, bot_factory=factory, notifier_factory=FakeNotifier,
            sleep=lambda s: None, ocr_check=lambda: True,
            grab_once=kw.pop("grab_once", lambda m: (SCREEN, {"left": 0, "top": 0})), **kw)
    a.made = made
    return a


def wait_for(cond, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_get_state_shape(tmp_path):
    a = make_api(tmp_path)
    st = a.get_state()
    assert STATE_KEYS <= set(st)
    assert st["status"] == "stopped" and st["fights"] == 0 and isinstance(st["log"], list)


def test_start_needs_trainer_spot(tmp_path):
    a = make_api(tmp_path)
    r = a.start()
    assert not r["ok"] and "trainer spot" in r["error"]


def test_start_pause_stop_cycle(tmp_path):
    a = make_api(tmp_path)
    a.set_trainer_spot(0.5, 0.5)
    assert a.start()["ok"]
    assert wait_for(lambda: a.get_state()["status"] == "running")
    assert not a.start()["ok"]                       # already running
    assert a.pause_toggle()["status"] == "paused"
    assert a.get_state()["status"] == "paused"
    assert a.pause_toggle()["status"] == "running"
    a.stop()
    assert wait_for(lambda: a.get_state()["status"] == "stopped")
    st = a.get_state()
    assert st["stop_reason"] == "Stop button pressed"
    assert a.history()["recent"][0]["stop_reason"] == "Stop button pressed"
    assert FakeNotifier.sent == []                   # user stops don't alert


def test_unexpected_stop_sends_alert(tmp_path):
    a = make_api(tmp_path, script=Script(State.UNKNOWN))
    a.save_settings({"unknown_timeout_s": 10})
    a.set_trainer_spot(0.5, 0.5)
    a.made.clear()
    a.start()
    assert wait_for(lambda: a.made and a.made[0]._unknown_since is not None)
    a.made[0]._unknown_since -= 100                  # pretend it's been unknown for long
    assert wait_for(lambda: a.get_state()["status"] == "stopped")
    assert wait_for(lambda: FakeNotifier.sent)
    title, message, _ = FakeNotifier.sent[0]
    assert "stopped" in title and "unrecognised" in message


def test_ocr_missing_needs_confirmation(tmp_path):
    a = make_api(tmp_path)
    a._ocr_ok = False
    a.set_trainer_spot(0.5, 0.5)
    r = a.start()
    assert not r["ok"] and "Tesseract" in r["confirm"]
    assert a.start(True)["ok"]
    a.shutdown()


def test_save_settings_validation(tmp_path):
    a = make_api(tmp_path)
    r = a.save_settings({"target_level": 0})
    assert not r["ok"] and "Target level" in r["error"]
    r = a.save_settings({"webhook_url": "https://evil.example/x"})
    assert not r["ok"] and "webhook" in r["error"].lower()
    r = a.save_settings({"break_len_min": [5, 2]})
    assert not r["ok"]
    r = a.save_settings({"move_name": "   "})
    assert not r["ok"]
    url = "https://discord.com/api/webhooks/1/secret"
    r = a.save_settings({"target_level": 60, "move_name": " Dark  Surge ", "webhook_url": url,
                         "alert_screenshot": True, "monitor": 2})
    assert r["ok"]
    s = a.get_settings()
    assert (s["target_level"], s["move_name"], s["webhook_url"], s["alert_screenshot"],
            s["monitor"]) == (60, "Dark Surge", url, True, 2)
    b = make_api(tmp_path)                           # stored in the data folder
    assert b.get_settings()["webhook_url"] == url and b.get_settings()["target_level"] == 60


def test_close_stops_bot_and_saves_session(tmp_path):
    a = make_api(tmp_path)
    a.set_trainer_spot(0.5, 0.5)
    a.start()
    assert wait_for(lambda: a.get_state()["status"] == "running")
    a.shutdown()
    assert a.get_state()["status"] == "stopped"
    assert a.made[0].stop_reason == "window closed"
    rows = a.history()["recent"]
    assert len(rows) == 1 and rows[0]["stop_reason"] == "window closed"
    assert rows[0]["ended_at"] is not None


def test_close_while_stopped_is_fine(tmp_path):
    make_api(tmp_path).shutdown()


def test_data_dir_frozen_vs_source(tmp_path, monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert paths.data_dir(create=False) == ROOT / paths.DATA_DIR_NAME
    assert paths.resource("ui/index.html") == ROOT / "ui" / "index.html"
    exe = tmp_path / "app" / "Loomian Trainer Bot.exe"
    exe.parent.mkdir()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "mei"), raising=False)
    d = paths.data_dir()
    assert d == exe.parent / "Loomian Trainer Bot data" and d.is_dir()
    assert paths.resource("ui/index.html") == tmp_path / "mei" / "ui" / "index.html"


def test_webhook_not_in_repo_files():
    ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert paths.DATA_DIR_NAME in ignore


def test_thumb_is_small_jpeg(tmp_path):
    a = make_api(tmp_path)
    a.set_trainer_spot(0.5, 0.5)
    a.start()
    assert wait_for(lambda: a.get_state()["thumb"] is not None)
    url = a.get_state()["thumb"]
    a.shutdown()
    assert url.startswith("data:image/jpeg;base64,")
    import cv2
    img = cv2.imdecode(np.frombuffer(base64.b64decode(url.split(",", 1)[1]), np.uint8),
                       cv2.IMREAD_COLOR)
    assert img.shape[1] <= 480
    assert tuple(img[int(100 * 0.25) + 1, int(100 * 0.25) + 1]) != (60, 60, 60)  # outlined box


def test_setup_screenshot_spot_and_template(tmp_path):
    a = make_api(tmp_path)
    shot = a.screenshot_for_setup()
    assert shot["ok"] and shot["w"] == 1920 and shot["h"] == 1008
    assert shot["img"].startswith("data:image/jpeg;base64,")
    assert a.set_trainer_spot(0.25, 0.75)["spot"] == [0.25, 0.75]
    assert not a.set_trainer_spot(2, 0.5)["ok"]
    assert a.save_template("fight", [0.1, 0.1, 0.2, 0.2])["ok"]
    assert (tmp_path / "templates" / "fight.png").is_file()
    assert a.save_template("move_dark_surge", [0.1, 0.1, 0.2, 0.2])["ok"]
    assert not a.save_template("../evil", [0.1, 0.1, 0.2, 0.2])["ok"]
    assert not a.save_template("fight", [0.1, 0.1, 0.1001, 0.1001])["ok"]   # too small


def test_templates_list_has_hints_and_move(tmp_path):
    a = make_api(tmp_path)
    names = [t["name"] for t in a.templates()]
    assert names[0] == "move_mega_punch" and "move_cancel" in names
    assert all(t["hint"] for t in a.templates())


def test_screenshot_failure_reported(tmp_path):
    def bad(m):
        raise ValueError("monitor 3 not found")
    a = make_api(tmp_path, grab_once=bad)
    r = a.screenshot_for_setup()
    assert not r["ok"] and "monitor 3" in r["error"]
    assert a.test_detection()[0].startswith("Could not grab")


def test_test_discord(tmp_path):
    a = make_api(tmp_path)
    assert a.test_discord()["ok"] is False
    a.save_settings({"webhook_url": "https://discord.com/api/webhooks/1/x"})
    assert a.test_discord()["ok"] is True


def test_history_unavailable_still_runs(tmp_path, monkeypatch):
    blocker = tmp_path / "history.db"
    blocker.mkdir()                                  # a folder where the db file should be
    a = make_api(tmp_path)
    h = a.history()
    assert h["available"] is False and h["recent"] == []
    a.set_trainer_spot(0.5, 0.5)
    assert a.start()["ok"]
    a.shutdown()


def test_only_methods_are_public(tmp_path):
    # pywebview exposes every public attribute to the page and walks into objects;
    # state stays private so it can't recurse into the window or the bot.
    a = make_api(tmp_path)
    for name in dir(a):
        if not name.startswith("_") and name != "made":
            assert callable(getattr(a, name)), name
