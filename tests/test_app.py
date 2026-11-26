import ast
import json
import random
from pathlib import Path

import cv2
import numpy as np
import pytest

from loomian_bot import app
from loomian_bot.bot import Bot
from loomian_bot.config import Config
from loomian_bot.states import DEFAULT_TEMPLATE_DIR, TEMPLATE_NAMES, State, Templates
from loomian_bot.vision import Match

ROOT = Path(__file__).resolve().parents[1]
FRAMES = Path(__file__).parent / "frames"


# --- settings -------------------------------------------------------------------------

def test_settings_round_trip(tmp_path):
    p = tmp_path / "settings.json"
    cfg = Config(party_size=5, target_level=60, human=False, session_minutes=90,
                 break_every_min=20, break_len_min=(2, 4), move_name="Sharpen")
    app.save_settings(p, cfg, monitor=2)
    loaded, monitor = app.load_settings(p)
    assert loaded == cfg
    assert monitor == 2


def test_missing_settings_give_defaults(tmp_path):
    cfg, monitor = app.load_settings(tmp_path / "nope.json")
    assert cfg == Config() and monitor == 1


@pytest.mark.parametrize("text", ["{not json", '{"break_len_min": 5}', '{"party_size": 3, "monitor": "x"}'])
def test_malformed_settings_give_defaults(tmp_path, text):
    p = tmp_path / "settings.json"
    p.write_text(text, encoding="utf-8")
    warnings = []
    cfg, monitor = app.load_settings(p, warn=warnings.append)
    assert monitor == 1
    if text.startswith('{"party_size"'):
        assert cfg.party_size == 3 and not warnings   # only the monitor was bad
    else:
        assert cfg == Config() and len(warnings) == 1


def test_config_from_fields_keeps_other_settings_and_validates():
    base = Config(poll_s=0.5, break_len_min=(2, 5))
    cfg = app.config_from_fields(base, " 6 ", "55", "30", "0", False)
    assert (cfg.party_size, cfg.target_level, cfg.session_minutes, cfg.break_every_min,
            cfg.human) == (6, 55, 30.0, 0.0, False)
    assert cfg.poll_s == 0.5 and cfg.break_len_min == (2, 5)
    with pytest.raises(ValueError, match="Party size"):
        app.config_from_fields(base, "abc", "55", "0", "0", True)
    with pytest.raises(ValueError, match="Target level"):
        app.config_from_fields(base, "7", "101", "0", "0", True)
    with pytest.raises(ValueError, match="Session"):
        app.config_from_fields(base, "7", "55", "-1", "0", True)
    assert app.parse_monitor("2") == 2
    with pytest.raises(ValueError):
        app.parse_monitor("0")


# --- template folder ------------------------------------------------------------------

def test_ensure_templates_copies_all_and_keeps_user_files(tmp_path):
    d = app.ensure_templates(tmp_path)
    assert d == tmp_path / "templates"
    for name in TEMPLATE_NAMES:
        assert (d / f"{name}.png").read_bytes() == (DEFAULT_TEMPLATE_DIR / f"{name}.png").read_bytes()
    Templates.load(d)  # loadable
    (d / "fight.png").write_bytes(b"user capture")
    (d / "trainer.png").unlink()
    app.ensure_templates(tmp_path)
    assert (d / "fight.png").read_bytes() == b"user capture"   # not overwritten
    assert (d / "trainer.png").is_file()                     # missing one restored


def test_reset_templates_restores_shipped(tmp_path):
    d = app.ensure_templates(tmp_path)
    for name in TEMPLATE_NAMES:
        (d / f"{name}.png").write_bytes(b"junk")
    app.reset_templates(tmp_path)
    for name in TEMPLATE_NAMES:
        assert (d / f"{name}.png").read_bytes() == (DEFAULT_TEMPLATE_DIR / f"{name}.png").read_bytes()


def test_template_hints_cover_every_template():
    assert set(app.TEMPLATE_HINTS) == set(TEMPLATE_NAMES)


# --- capture tool ---------------------------------------------------------------------

def test_fit_scale_and_display_to_full():
    assert app.fit_scale(1920, 1080, 1920, 1080) == 1.0
    assert app.fit_scale(1920, 1080, 3840, 2160) == 1.0          # never enlarges
    s = app.fit_scale(3840, 2160, 1920, 1080)
    assert s == 0.5
    # dragged right-to-left, bottom-to-top, and partly off the image
    assert app.display_to_full((110, 60, 10, 20), s, 3840, 2160) == (20, 40, 220, 120)
    assert app.display_to_full((-5, -5, 5000, 5000), s, 3840, 2160) == (0, 0, 3840, 2160)


def test_save_template_crop_full_resolution(tmp_path):
    screen = np.random.default_rng(0).integers(0, 255, (200, 300, 3), dtype=np.uint8)
    path = app.save_template_crop(screen, (10, 20, 110, 70), "fight", tmp_path)
    assert path == tmp_path / "fight.png"
    img = cv2.imread(str(path))
    assert img.shape == (50, 100, 3)
    assert np.array_equal(img, screen[20:70, 10:110])
    with pytest.raises(ValueError):
        app.save_template_crop(screen, (0, 0, 3, 3), "fight", tmp_path)
    with pytest.raises(ValueError):
        app.save_template_crop(screen, (0, 0, 50, 50), "not_a_template", tmp_path)


def test_describe_detection_on_real_frame():
    t = Templates.load(DEFAULT_TEMPLATE_DIR)
    screen = cv2.imread(str(FRAMES / "battle_menu.png"))
    from loomian_bot.states import classify
    lines = app.describe_detection(screen, t, classify, lambda s: [55, 40])
    text = "\n".join(lines)
    assert "detected state: " + State.BATTLE_MENU.value in text
    assert "click box:" in text
    assert "fight" in lines[2]
    assert "OCR levels: 55 40" in text


def test_grab_once_with_real_grabber_class_and_fake_mss():
    from loomian_bot.capture import ScreenGrabber

    closed = []

    class FakeSct:
        monitors = [{"left": 0, "top": 0, "width": 40, "height": 20},
                    {"left": 0, "top": 0, "width": 40, "height": 20}]

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def grab(self, mon):
            return np.zeros((mon["height"], mon["width"], 4), np.uint8)

        def close(self):
            closed.append(1)

    screen, mon = app.grab_once(1, lambda m: ScreenGrabber(m, factory=FakeSct))
    assert screen.shape == (20, 40, 3)
    assert mon["width"] == 40 and closed == [1]


# --- building the bot -----------------------------------------------------------------

class FakeGrabber:
    def __init__(self, monitor):
        self.monitor_n = monitor
        self.offset = (-1920, 0)

    def grab(self):
        return np.zeros((10, 10, 3), np.uint8)


class FakeMouseFactory:
    def __init__(self, fail=None):
        self.made = []
        self.fail = fail

    def __call__(self, human, offset, should_stop=lambda: False):
        outer = self

        class M:
            def __init__(self):
                self.human, self.offset, self.clicks = human, offset, []
                self.should_stop = should_stop
                self.result = True

            def click(self, x, y):
                if outer.fail is not None:
                    raise outer.fail
                if not self.result:
                    return False
                self.clicks.append((x, y))
                return True

        m = M()
        self.made.append(m)
        return m


def test_build_bot_wires_offset_grab_and_config(tmp_path):
    d = app.ensure_templates(tmp_path)
    mf = FakeMouseFactory()
    logs, clicks = [], []
    cfg = Config(human=False)
    bot = app.build_bot(cfg, d, 2, logs.append, on_click=lambda x, y: clicks.append((x, y)),
                        grabber_factory=FakeGrabber, mouse_factory=mf, rng=random.Random(0))
    assert isinstance(bot, Bot)
    assert bot.config is cfg and bot.log == logs.append
    inner = mf.made[0]
    assert inner.offset == (-1920, 0) and inner.human is False
    assert bot.grab().shape == (10, 10, 3)
    assert isinstance(bot.templates, Templates)
    assert bot.templates_dir == d          # user's folder: move_<name>.png fallbacks live there
    bot.mouse.click(5, 6)
    assert inner.clicks == [(5, 6)] and clicks == [(5, 6)]


def test_build_bot_wires_should_stop_into_mouse(tmp_path):
    d = app.ensure_templates(tmp_path)
    mf = FakeMouseFactory()
    bot = app.build_bot(Config(), d, 1, lambda s: None, grabber_factory=FakeGrabber,
                        mouse_factory=mf)
    inner = mf.made[0]
    assert inner.should_stop() is False
    bot.stop("user")
    assert inner.should_stop() is True


def test_aborted_click_is_not_reported(tmp_path):
    d = app.ensure_templates(tmp_path)
    mf = FakeMouseFactory()
    clicks = []
    bot = app.build_bot(Config(), d, 1, lambda s: None, on_click=lambda x, y: clicks.append(1),
                        grabber_factory=FakeGrabber, mouse_factory=mf)
    mf.made[0].result = False
    bot.mouse.click(1, 1)
    assert clicks == []


def test_failsafe_stops_bot_immediately(tmp_path):
    class FailSafeException(Exception):
        pass

    d = app.ensure_templates(tmp_path)
    bot = app.build_bot(Config(), d, 1, lambda s: None, grabber_factory=FakeGrabber,
                        mouse_factory=FakeMouseFactory(fail=FailSafeException()))
    bot.mouse.click(1, 1)
    assert not bot.running and "failsafe" in bot.stop_reason


def test_other_mouse_errors_propagate(tmp_path):
    d = app.ensure_templates(tmp_path)
    bot = app.build_bot(Config(), d, 1, lambda s: None, grabber_factory=FakeGrabber,
                        mouse_factory=FakeMouseFactory(fail=RuntimeError("x")))
    with pytest.raises(RuntimeError):
        bot.mouse.click(1, 1)
    assert bot.running


def test_build_bot_missing_template_raises(tmp_path):
    (tmp_path / "templates").mkdir()
    with pytest.raises(FileNotFoundError):
        app.build_bot(Config(), tmp_path / "templates", 1, print,
                      grabber_factory=FakeGrabber, mouse_factory=FakeMouseFactory())


# --- gui.py consistency (tkinter is not importable here) -----------------------------

def test_gui_only_uses_existing_app_names():
    tree = ast.parse((ROOT / "loomian_bot" / "gui.py").read_text(encoding="utf-8"))
    used = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) \
                and node.value.id == "app":
            used.add(node.attr)
        if isinstance(node, ast.ImportFrom) and node.module in ("app", "loomian_bot.app"):
            used.update(a.name for a in node.names)
    assert used, "gui.py should use loomian_bot.app"
    missing = sorted(n for n in used if not hasattr(app, n))
    assert not missing, f"gui.py uses names app.py lacks: {missing}"


def test_gui_and_run_compile():
    for rel in ("loomian_bot/gui.py", "run.py"):
        compile((ROOT / rel).read_text(encoding="utf-8"), rel, "exec")


def test_zip_contains_what_logan_needs(tmp_path):
    import importlib.util
    import zipfile
    spec = importlib.util.spec_from_file_location("make_zip", ROOT / "tools" / "make_zip.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = mod.build(tmp_path / "bot.zip")
    names = set(zipfile.ZipFile(out).namelist())
    for need in ("run.py", "start.bat", "README.md", "requirements.txt",
                 "loomian_bot/gui.py", "loomian_bot/app.py", "loomian_bot/bot.py"):
        assert f"loomian-bot/{need}" in names
    for name in TEMPLATE_NAMES:
        assert f"loomian-bot/loomian_bot/templates/{name}.png" in names
    assert not any("tests/" in n or "assets/" in n or ".superpowers" in n for n in names)
    z = zipfile.ZipFile(out)
    for n in names:   # byte-for-byte copies of the source files
        assert z.read(n) == (ROOT / n.split("/", 1)[1]).read_bytes(), n


def test_start_bat_crlf_and_checks_it_was_unzipped():
    data = (ROOT / "start.bat").read_bytes()
    assert data.count(b"\n") == data.count(b"\r\n")
    lines = data.decode("ascii").split("\r\n")
    guard = next(i for i, ln in enumerate(lines) if 'if exist "run.py"' in ln)
    assert guard < next(i for i, ln in enumerate(lines) if ln.startswith("py -3"))
    assert "Unzip the whole folder first, then run start.bat from inside it." in data.decode()


def test_trainer_spot_saved_and_loaded(tmp_path):
    p = tmp_path / app.SETTINGS_FILE
    cfg = Config(trainer_spot=(0.58, 0.51))
    app.save_settings(p, cfg, 2)
    loaded, mon = app.load_settings(p)
    assert loaded.trainer_spot == (0.58, 0.51) and mon == 2
    cfg2 = app.config_from_fields(loaded, "7", "55", "0", "0", True)
    assert cfg2.trainer_spot == (0.58, 0.51)


def test_out_of_range_trainer_spot_ignored(tmp_path):
    p = tmp_path / app.SETTINGS_FILE
    p.write_text('{"trainer_spot": [3, 0.5]}', encoding="utf-8")
    loaded, _ = app.load_settings(p)
    assert loaded.trainer_spot is None


def test_display_point_to_fraction():
    assert app.display_point_to_fraction(480, 270, 0.5, 1920, 1080) == (0.5, 0.5)
    assert app.display_point_to_fraction(-5, 2000, 1.0, 1920, 1080) == (0.0, 1.0)
