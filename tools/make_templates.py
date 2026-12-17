"""Cut the shipped templates and labelled test frames out of the recording.

Re-runnable: extracts frames from assets/recording.mp4 with ffmpeg at fixed
timestamps, crops templates at fixed coordinates, and writes
loomian_bot/templates/*.png and tests/frames/*.png.

All templates are stored at the recording's resolution (1920x1008).
reassign_box and reassign_text come from a reference screenshot
(assets/reassign_prompt.png), which is at a smaller scale; they are resized
by REASSIGN_SCALE to match.

Usage: python tools/make_templates.py
"""
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
VIDEO = ROOT / "assets" / "recording.mp4"
SCREENSHOT = ROOT / "assets" / "reassign_prompt.png"
TEMPLATE_DIR = ROOT / "loomian_bot" / "templates"
FRAME_DIR = ROOT / "tests" / "frames"

# Box in the screenshot is 189 px tall; the same box in the recording is 284 px.
REASSIGN_SCALE = 1.5
# x0, y0, x1, y1 in the screenshot; both resized by REASSIGN_SCALE
SCREENSHOT_CROPS = {
    "reassign_box": (755, 206, 939, 395),   # white Yes/No box
    "reassign_text": (446, 68, 862, 116),   # "reassign its moves"
}

# name -> (timestamp seconds, (x0, y0, x1, y1)) in 1920x1008 recording frames
TEMPLATE_CROPS = {
    "evolve_cancel": (85.0, (1346, 920, 1570, 976)),   # blue Cancel button
    "text_arrow": (75.0, (1588, 240, 1642, 278)),      # red triangle + white margin
    "mega_punch": (59.5, (1472, 686, 1770, 738)),      # "Mega Punc" (no checkmark)
    "fight": (58.75, (1085, 760, 1370, 835)),          # Fight button icon + label
    "battle_hud": (58.75, (90, 368, 445, 412)),        # "Ragoon  LV55" nameplate
    "trainer": (110.5, (1095, 340, 1170, 470)),        # Mark standing, head + torso
    "rematch_text": (4.0, (306, 115, 1255, 185)),      # "Wanna see my cool Loomians"
    "switch_no": (53.75, (1385, 505, 1612, 752)),      # blue Yes/No box (switch prompt)
}

# Labelled real frames for tests (full resolution, PNG).
TEST_FRAMES = {
    "overworld.png": 111.0,       # trainer standing right of the player
    "battle_menu.png": 32.25,     # Fight/Items/Run/Loomians (other fight than template)
    "move_list.png": 33.0,        # Mega Punch top-right, Fight centre, Cancel
    "in_battle.png": 21.0,        # HUD only, no menu
    "xp_panel.png": 24.0,         # left-side party levels, HUD hidden
    "text_box.png": 103.5,        # "Congratulations!" box with red triangle
    "trainer_text.png": 75.0,     # trainer dialogue with red triangle
    "evolving_cancel.png": 88.0,  # purple screen, Cancel bottom-right
    "reassign.png": 48.0,         # reassign prompt over XP panel
    "rematch.png": 4.0,           # "Wanna see my cool Loomians again?" + white Yes/No
    "switch_prompt.png": 53.75,   # "Will you switch Loomians?" + blue Yes/No
}


def grab(t: float, out: Path) -> None:
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{t}", "-i", str(VIDEO),
         "-frames:v", "1", str(out)],
        check=True)


def main() -> int:
    TEMPLATE_DIR.mkdir(parents=True, exist_ok=True)
    FRAME_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        cache = {}

        def frame(t):
            if t not in cache:
                p = Path(tmp) / f"{t}.png"
                grab(t, p)
                cache[t] = cv2.imread(str(p))
            return cache[t]

        for name, (t, (x0, y0, x1, y1)) in TEMPLATE_CROPS.items():
            cv2.imwrite(str(TEMPLATE_DIR / f"{name}.png"), frame(t)[y0:y1, x0:x1])

        shot = cv2.imread(str(SCREENSHOT))
        for name, (x0, y0, x1, y1) in SCREENSHOT_CROPS.items():
            img = cv2.resize(shot[y0:y1, x0:x1], None, fx=REASSIGN_SCALE,
                             fy=REASSIGN_SCALE, interpolation=cv2.INTER_CUBIC)
            cv2.imwrite(str(TEMPLATE_DIR / f"{name}.png"), img)

        for name, t in TEST_FRAMES.items():
            cv2.imwrite(str(FRAME_DIR / name), frame(t), [cv2.IMWRITE_PNG_COMPRESSION, 9])
    print(f"wrote templates to {TEMPLATE_DIR} and frames to {FRAME_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
