from pathlib import Path
import shutil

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
        "REASSIGN", "EVOLVING", "TEXT", "MOVE_LIST", "BATTLE_MENU",
        "IN_BATTLE", "OVERWORLD", "UNKNOWN"]


def test_load_default_dir_has_all_templates(t):
    assert TEMPLATE_NAMES == ("reassign_box", "evolve_cancel", "text_arrow",
                              "mega_punch", "fight", "battle_hud", "trainer")
    for name in TEMPLATE_NAMES:
        img = getattr(t, name)
        assert img.ndim == 3 and img.shape[2] == 3, name


def test_load_missing_file_names_it(tmp_path):
    for name in TEMPLATE_NAMES:
        if name != "text_arrow":
            shutil.copy(TEMPLATE_DIR / f"{name}.png", tmp_path)
    with pytest.raises(FileNotFoundError, match="text_arrow.png"):
        Templates.load(tmp_path)


# frame -> expected state, and box (x0,y0,x1,y1) the click/detection point must fall in
CASES = {
    "reassign.png": (State.REASSIGN, (1345, 510, 1618, 603)),     # "No" row of the box
    "evolving_cancel.png": (State.EVOLVING, (1346, 920, 1570, 976)),
    "text_box.png": (State.TEXT, (1588, 240, 1642, 278)),
    "trainer_text.png": (State.TEXT, (1588, 240, 1642, 278)),
    "move_list.png": (State.MOVE_LIST, (1410, 680, 1870, 790)),   # Mega Punch button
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
    assert inside(m.center, (1410 * k, 680 * k, 1870 * k, 790 * k))


def test_logans_reassign_screenshot(t):
    shot = cv2.imread(str(ROOT / "assets" / "reassign_prompt.png"))
    state, m = classify(shot, t)
    assert state is State.REASSIGN
    # Yes/No box in the screenshot spans y 206..394, x 755..938
    x, y = m.center
    assert 755 <= x <= 938
    assert (206 + 394) / 2 < y <= 394


def _composite_box(base, scale, at):
    box = cv2.resize(cv2.imread(str(TEMPLATE_DIR / "reassign_box.png")), None,
                     fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    x, y = at
    h, w = box.shape[:2]
    out = base.copy()
    out[y:y + h, x:x + w] = box
    return out, (x, y, x + w, y + h)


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


def test_blank_screen_is_unknown(t):
    import numpy as np
    assert classify(np.zeros((1008, 1920, 3), np.uint8), t) == (State.UNKNOWN, None)
