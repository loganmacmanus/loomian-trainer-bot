from pathlib import Path
import shutil
import time

import cv2
import pytest

from loomian_bot.states import TEMPLATE_NAMES, State, Templates, classify

FRAMES = Path(__file__).parent / "frames"
ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_DIR = ROOT / "loomian_bot" / "templates"


@pytest.fixture(scope="module")
def t():
    return Templates.load()


def frame(name):
    img = cv2.imread(str(FRAMES / name))
    assert img is not None, name
    return img


def inside(pt, box):
    x, y = pt
    x0, y0, x1, y1 = box
    return x0 <= x <= x1 and y0 <= y <= y1


def test_state_enum_members():
    assert [s.name for s in State] == [
        "REASSIGN", "SWITCH_PROMPT", "REMATCH", "MASTERY", "EVOLVING", "TEXT", "MOVE_LIST",
        "BATTLE_MENU", "IN_BATTLE", "OVERWORLD", "UNKNOWN"]


def test_load_default_dir_has_all_templates(t):
    assert TEMPLATE_NAMES == ("reassign_box", "reassign_text", "rematch_text",
                              "switch_no", "evolve_cancel", "text_arrow",
                              "mega_punch", "fight", "battle_hud", "overworld_ui",
                              "mastery_title", "mastery_ok", "move_cancel", "trainer")
    for name in TEMPLATE_NAMES:
        img = getattr(t, name)
        assert img.ndim == 3 and img.shape[2] == 3, name


@pytest.mark.parametrize("missing", ["text_arrow", "reassign_text", "rematch_text",
                                     "switch_no", "move_cancel"])
def test_load_missing_file_names_it(tmp_path, missing):
    for name in TEMPLATE_NAMES:
        if name != missing:
            shutil.copy(TEMPLATE_DIR / f"{name}.png", tmp_path)
    with pytest.raises(FileNotFoundError, match=f"{missing}.png"):
        Templates.load(tmp_path)


# frame -> expected state, and box (x0,y0,x1,y1) the click/detection point must fall in
CASES = {
    "reassign.png": (State.REASSIGN, (1345, 490, 1618, 548)),     # "No" glyph rows of the box
    "switch_prompt.png": (State.SWITCH_PROMPT, (1385, 655, 1612, 714)),  # blue box "No" glyph
    "rematch.png": (State.REMATCH, (1345, 340, 1618, 460)),       # "Yes" row of the box
    "text_box.png": (State.TEXT, (1588, 240, 1642, 278)),
    "trainer_text.png": (State.TEXT, (1588, 240, 1642, 278)),
    "move_list.png": (State.MOVE_LIST, (1015, 868, 1485, 980)),   # Cancel button
    "battle_menu.png": (State.BATTLE_MENU, (1020, 745, 1480, 850)),  # Fight button
    "in_battle.png": (State.IN_BATTLE, (30, 350, 500, 420)),      # Ragoon nameplate
    "overworld.png": (State.OVERWORLD, (1060, 330, 1180, 600)),   # Mark
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_labelled_frames(t, name):
    expected, box = CASES[name]
    state, m = classify(frame(name), t)
    assert state is expected
    assert m is not None
    assert inside(m.center, box), m


# rows (y0, y1) of the "No" glyph and the bottom of the "Yes" glyph in each frame
NO_GLYPH = {"reassign.png": (490, 548, 434), "switch_prompt.png": (655, 714, 600)}


@pytest.mark.parametrize("name", sorted(NO_GLYPH))
def test_no_click_jitter_stays_on_no_glyph(t, name):
    import random
    from loomian_bot.human import jitter_point
    y0, y1, yes_bottom = NO_GLYPH[name]
    _, m = classify(frame(name), t)
    for seed in range(500):
        _, y = jitter_point(m, random.Random(seed))
        assert y0 <= y <= y1
        assert y - yes_bottom >= 50      # well clear of "Yes"


def test_evolving_returns_no_click_target(t):
    # Never hand the Cancel button's coordinates to the click layer.
    assert classify(frame("evolving_cancel.png"), t) == (State.EVOLVING, None)


TRIANGLE = (1588, 240, 1642, 278)  # red triangle in text_box / trainer_text at 1920x1008
TEXT_FRAMES = ("text_box.png", "trainer_text.png")
NON_TEXT_FRAMES = tuple(sorted(p.name for p in FRAMES.glob("*.png")
                               if p.name not in TEXT_FRAMES))


def _resize_w(img, width):
    k = width / img.shape[1]
    interp = cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC
    return cv2.resize(img, (width, round(img.shape[0] * k)), interpolation=interp), k


@pytest.mark.parametrize("width", [1600, 2400])   # 0.83x and 1.25x
@pytest.mark.parametrize("name", TEXT_FRAMES)
def test_text_arrow_found_off_scale(t, name, width):
    img, k = _resize_w(frame(name), width)
    state, m = classify(img, Templates.load())
    assert state is State.TEXT
    x0, y0, x1, y1 = TRIANGLE
    assert inside(m.center, (x0 * k, y0 * k, x1 * k, y1 * k)), m


@pytest.mark.parametrize("name", TEXT_FRAMES)
def test_text_arrow_found_when_rendered_softer(t, name):
    # Different anti-aliasing: 1.25x upscale then a light blur.
    img, k = _resize_w(frame(name), 2400)
    img = cv2.GaussianBlur(img, (0, 0), 1.2)
    state, m = classify(img, Templates.load())
    assert state is State.TEXT
    x0, y0, x1, y1 = TRIANGLE
    assert inside(m.center, (x0 * k, y0 * k, x1 * k, y1 * k)), m


@pytest.mark.parametrize("width", [1920, 1600, 2400])
@pytest.mark.parametrize("name", NON_TEXT_FRAMES)
def test_non_text_frames_never_text(t, name, width):
    img, _ = _resize_w(frame(name), width)
    assert classify(img, Templates.load())[0] is not State.TEXT


def test_text_arrow_rejects_grey_triangle(t):
    # Same shape without the red colour must not count as a text arrow.
    img = frame("text_box.png")
    x0, y0, x1, y1 = TRIANGLE
    grey = cv2.cvtColor(cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY),
                        cv2.COLOR_GRAY2BGR)
    img[y0:y1, x0:x1] = grey
    assert classify(img, Templates.load())[0] is not State.TEXT


def test_xp_panel_is_unknown(t):
    # HUD hidden, trainer only visible in battle view: nothing to click.
    assert classify(frame("xp_panel.png"), t) == (State.UNKNOWN, None)


def test_move_list_beats_battle_menu_even_though_fight_is_visible(t):
    from loomian_bot.vision import find_template
    screen = frame("move_list.png")
    assert find_template(screen, t.fight, 0.8) is not None
    assert classify(screen, t)[0] is State.MOVE_LIST


def test_move_list_resized_to_1600_wide(t):
    screen = frame("move_list.png")
    small = cv2.resize(screen, (1600, round(screen.shape[0] * 1600 / 1920)),
                       interpolation=cv2.INTER_AREA)
    state, m = classify(small, t)
    assert state is State.MOVE_LIST
    k = 1600 / 1920
    assert inside(m.center, (1015 * k, 868 * k, 1485 * k, 980 * k))   # Cancel button


def test_logans_reassign_screenshot(t):
    shot = cv2.imread(str(ROOT / "assets" / "reassign_prompt.png"))
    state, m = classify(shot, t)
    assert state is State.REASSIGN
    # Yes/No box in the screenshot spans y 206..394, x 755..938
    x, y = m.center
    assert 755 <= x <= 938
    assert (206 + 394) / 2 < y <= 394


def _paste(img, name, scale, at):
    piece = cv2.resize(cv2.imread(str(TEMPLATE_DIR / f"{name}.png")), None,
                       fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    x, y = at
    h, w = piece.shape[:2]
    img[y:y + h, x:x + w] = piece
    return (x, y, x + w, y + h)


def _composite_box(base, scale, at, question="reassign_text"):
    """Paste the Yes/No box at `at` and, unless question is None, the question
    text above-left of it (as in the real prompt), both scaled by `scale`."""
    out = base.copy()
    box = _paste(out, "reassign_box", scale, at)
    if question is not None:
        _paste(out, question, scale, (int(at[0] - 1000 * scale), int(at[1] - 200 * scale)))
    return out, box


def test_reassign_box_scaled_075_on_real_frame(t):
    screen, (x0, y0, x1, y1) = _composite_box(frame("in_battle.png"), 0.75, (1300, 300))
    state, m = classify(screen, t)
    assert state is State.REASSIGN
    third = y0 + (y1 - y0) * 2 / 3
    assert inside(m.center, (x0, third, x1, y1)), (m, (x0, y0, x1, y1))


def test_reassign_wins_over_evolution_screen(t):
    screen, (x0, y0, x1, y1) = _composite_box(frame("evolving_cancel.png"), 1.0, (1345, 320))
    state, m = classify(screen, t)
    assert state is State.REASSIGN
    assert inside(m.center, (x0, y0 + (y1 - y0) * 2 / 3, x1, y1))


def test_reassign_box_without_question_text_is_unknown(t):
    screen, _ = _composite_box(frame("in_battle.png"), 1.0, (1345, 320), question=None)
    assert classify(screen, t) == (State.UNKNOWN, None)


def test_rematch_question_clicks_yes(t):
    screen, (x0, y0, x1, y1) = _composite_box(frame("in_battle.png"), 0.75, (1300, 300),
                                              question="rematch_text")
    state, m = classify(screen, t)
    assert state is State.REMATCH
    assert inside(m.center, (x0, y0, x1, y0 + (y1 - y0) / 2)), m


def test_rematch_frame_click_is_on_yes_not_no(t):
    _, m = classify(frame("rematch.png"), t)
    # box spans y 320..603 in the recording; "Yes" is the upper half
    assert m.center[1] < (320 + 603) / 2


def test_worst_case_classify_time():
    worst = 0.0
    for p in sorted(FRAMES.glob("*.png")):
        img = cv2.imread(str(p))
        tm = Templates.load()  # cold scale cache: the slow path
        for _ in range(2):     # cold, then warm
            a = time.perf_counter()
            classify(img, tm)
            worst = max(worst, time.perf_counter() - a)
    print(f"worst classify: {worst:.3f}s")
    assert worst < 1.5


def test_blank_screen_is_unknown(t):
    import numpy as np
    assert classify(np.zeros((1008, 1920, 3), np.uint8), t) == (State.UNKNOWN, None)


def test_templates_load_from_non_ascii_folder(tmp_path):
    d = tmp_path / "Lögän bot ✓" / "templates"
    shutil.copytree(Path(__file__).resolve().parents[1] / "loomian_bot" / "templates", d)
    t = Templates.load(d)
    ref = Templates.load()
    for name in TEMPLATE_NAMES:
        assert (getattr(t, name) == getattr(ref, name)).all()
    frame = cv2.imread(str(Path(__file__).parent / "frames" / "battle_menu.png"))
    assert classify(frame, t)[0] is State.BATTLE_MENU


@pytest.mark.parametrize("content", [b"", b"not a png"])
def test_templates_load_unreadable_file_raises_value_error(tmp_path, content):
    d = tmp_path / "templates"
    shutil.copytree(Path(__file__).resolve().parents[1] / "loomian_bot" / "templates", d)
    (d / "fight.png").write_bytes(content)
    with pytest.raises(ValueError, match="fight.png"):
        Templates.load(d)


def test_templates_load_missing_file_names_it(tmp_path):
    d = tmp_path / "templates"
    shutil.copytree(Path(__file__).resolve().parents[1] / "loomian_bot" / "templates", d)
    (d / "overworld_ui.png").unlink()
    with pytest.raises(FileNotFoundError, match="overworld_ui.png"):
        Templates.load(d)


def test_trainer_template_is_optional(tmp_path):
    d = tmp_path / "templates"
    shutil.copytree(Path(__file__).resolve().parents[1] / "loomian_bot" / "templates", d)
    (d / "trainer.png").unlink()
    t = Templates.load(d)
    assert t.trainer is None
    state, m = classify(frame("overworld.png"), t)
    assert state is State.OVERWORLD and m is None


def test_overworld_detected_without_trainer_match(t):
    # Trainer picture that can't match (e.g. captured at another camera zoom):
    # the 'All Discs' button alone still says OVERWORLD.
    img = frame("overworld.png").copy()
    img[:880, :] = 0          # hide the whole world, keep the bottom disc bar
    state, _ = classify(img, t)
    assert state is State.OVERWORLD


def test_move_cancel_absent_in_other_frames(t):
    # The battle menu's Run button sits where Cancel does; the evolution screen has its
    # own (blue) Cancel button. Neither may look like the move list's Cancel.
    from loomian_bot.states import _find, _Screen
    for p in sorted(FRAMES.glob("*.png")):
        if p.name != "move_list.png":
            assert _find(_Screen(frame(p.name)), t, "move_cancel") is None, p.name


def test_overworld_ui_absent_in_battle_frames(t):
    from loomian_bot.states import _find, _Screen
    for name in ("in_battle.png", "battle_menu.png", "move_list.png", "xp_panel.png",
                 "text_box.png", "trainer_text.png", "evolving_cancel.png"):
        assert _find(_Screen(frame(name)), t, "overworld_ui") is None, name


OK_BOX = (612, 549, 812, 604)   # OK button in tests/frames/mastery.png (reference screenshot)


def test_mastery_panel_clicks_ok(t):
    state, m = classify(frame("mastery.png"), t)
    assert state is State.MASTERY
    assert inside(m.center, OK_BOX)


def _put(dst, src, x, y):
    dst[y:y + src.shape[0], x:x + src.shape[1]] = src


def test_mastery_ok_found_wherever_it_moves(t):
    """The OK button sits lower when the panel lists more Loomians: find it anywhere."""
    shot = frame("mastery.png")
    title, ok = shot[92:145, 288:735], shot[549:604, 612:812]
    for scale, (ox, oy) in ((1.0, (1300, 800)), (0.8, (300, 700)), (1.25, (900, 300))):
        canvas = frame("in_battle.png").copy()
        tt = cv2.resize(title, None, fx=scale, fy=scale)
        oo = cv2.resize(ok, None, fx=scale, fy=scale)
        _put(canvas, tt, 700, 60)
        _put(canvas, oo, ox, oy)
        state, m = classify(canvas, t)
        assert state is State.MASTERY, scale
        assert ox <= m.center[0] <= ox + oo.shape[1] and oy <= m.center[1] <= oy + oo.shape[0]


def test_mastery_title_without_ok_gives_no_click(t):
    shot = frame("mastery.png").copy()
    shot[540:620, 590:840] = shot[650:730, 590:840]   # cover the OK button with plain panel
    state, m = classify(shot, t)
    assert state is State.MASTERY and m is None
