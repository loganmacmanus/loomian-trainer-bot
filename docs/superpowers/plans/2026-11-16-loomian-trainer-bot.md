# Loomian Trainer Bot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Windows Python app with a small window that repeatedly battles one Loomian Legacy trainer with Mega Punch until every party member is Lv55.

**Architecture:** A pure `classify(screen) -> State` function (OpenCV template matching, fixed priority order) drives a `Bot.step()` loop with injected screen-grab and mouse objects, so all logic is testable on real video frames without a game. A tkinter GUI wraps it with Start/Stop, a template capture tool and an F8 panic key.

**Tech Stack:** Python 3.10+, opencv-python, numpy, mss, pyautogui, pynput, pytesseract (+ Tesseract-OCR install), tkinter, pytest.

**Spec:** `docs/superpowers/specs/2026-11-16-loomian-trainer-bot-design.md`

## Global Constraints
- Screen capture + mouse only. No game injection or memory reads.
- Never click the evolution Cancel button. Never click Yes on "reassign its moves?".
- Reassign prompt is checked first on every frame (can appear mid-evolution).
- Unrecognised screen for longer than `unknown_timeout_s` (default 25) → stop and beep.
- Stop target: all `party_size` (default 6) levels ≥ `target_level` (default 55); bot finishes the current battle and stops at the overworld instead of clicking the trainer.
- Windows: call `SetProcessDpiAwareness(2)` before any capture so mss and pyautogui coordinates agree.
- Panic key F8 stops instantly; pyautogui FAILSAFE (mouse to a corner) stays on.

## Review Focus
1. Windows display scaling at 125%/150% → screen coords and click coords must match (DPI awareness; test that `to_screen()` adds monitor offset).
2. User's screen size differs from the 1920x1008 recording → multi-scale matching (0.6–1.6) must still find shipped templates (test with resized real frame).
3. Battle menu buttons sliding in → bot must not click until the match position is stable across two frames.
4. OCR reads Ragoon's own HUD "LV55" or misses a row → only accept a reading with exactly `party_size` levels; otherwise ignore it.
5. Trainer not found (camera moved, player walked past) → retry 3 times, then stop and beep, never click blindly.

---

### Task 1: Template matching core
**Files:** Create `loomian_bot/vision.py`, `tests/test_vision.py`
**Interfaces — Produces:** `Match(x:int, y:int, w:int, h:int, score:float, scale:float)` with `.center -> (int,int)`; `find_template(screen: np.ndarray, tmpl: np.ndarray, threshold: float=0.8, scales: Sequence[float]=SCALES) -> Match|None`; `SCALES = (1.0, 0.9, 1.1, 0.8, 1.25, 0.7, 1.4, 0.6, 1.6)`.
- [ ] Tests: template cut from a synthetic image is found at its exact spot (score > 0.95); same template found in the image resized ×1.25 (center within 4px of expected); returns None on a blank image.
- [ ] Run, expect FAIL. Implement with `cv2.matchTemplate(TM_CCOEFF_NORMED)` on grayscale, best score over scales, skip scales where template exceeds screen. Run, expect PASS. Commit.

### Task 2: Screen states and shipped templates
**Files:** Create `loomian_bot/states.py`, `loomian_bot/templates/*.png`, `tools/make_templates.py`, `tests/frames/*.png`, `tests/test_states.py`
**Interfaces — Consumes:** `find_template`. **Produces:** `State` enum `REASSIGN, EVOLVING, TEXT, MOVE_LIST, BATTLE_MENU, IN_BATTLE, OVERWORLD, UNKNOWN`; `Templates.load(dir) -> Templates`; `classify(screen, t: Templates) -> tuple[State, Match|None]`.
Templates (names fixed): `reassign_box` (Yes/No box, from a reference screenshot), `evolve_cancel`, `text_arrow`, `mega_punch`, `fight`, `battle_hud` (Ragoon nameplate), `trainer`.
Priority: REASSIGN → EVOLVING → TEXT → MOVE_LIST → BATTLE_MENU → IN_BATTLE → OVERWORLD(trainer) → UNKNOWN. Match for REASSIGN points at the lower third of the box (the "No").
- [ ] `tools/make_templates.py` cuts templates from video frames at fixed coords; save 8 labelled real frames to `tests/frames/`.
- [ ] Tests: each labelled frame classifies to its state (move list frame → MOVE_LIST not BATTLE_MENU; evolution frame with Cancel → EVOLVING; text box frame → TEXT; reassign screenshot → REASSIGN with click y in lower half of box).
- [ ] Run/FAIL, implement, run/PASS, commit.

### Task 3: Level reading
**Files:** Create `loomian_bot/levels.py`, `tests/test_levels.py`
**Produces:** `parse_levels(text:str) -> list[int]` (regex `L[vV]\s*(\d{1,3})`, also accepts OCR `LV5S`→55 via `S→5, O→0` fix); `read_levels(screen, region_frac=(0,0.2,0.16,0.95)) -> list[int]`; `target_reached(levels, party_size, target) -> bool` (False unless `len(levels)==party_size`).
- [ ] Tests: `parse_levels("LV55\nLV55\nLv31 +1045 XP\nLV29")==[55,55,31,29]`; `target_reached([55]*5, 6, 55) is False`; `target_reached([55,56,55,55,55,57],6,55) is True`; `target_reached([55]*5+[54],6,55) is False`. If tesseract present, real XP-panel frame reads 6 levels.
- [ ] Run/FAIL, implement (upscale ×3, threshold, `--psm 6`), run/PASS, commit.

### Task 4: Human-like input
**Files:** Create `loomian_bot/human.py`, `tests/test_human.py`
**Produces:** `bezier_path(start, end, rng) -> list[(int,int)]`; `jitter_point(match: Match, rng, margin=0.25) -> (int,int)`; `human_delay(rng, base=0.35) -> float`; `class Mouse` with `click(x,y)` (real: pyautogui, move along path, hold 60–140 ms) and `fast` mode (direct move).
- [ ] Tests: path starts at start, ends at end, ≥10 points; jitter always inside the middle 50% of the box over 1000 seeds; delays in [0.15, 3.0] and not all equal.
- [ ] Run/FAIL, implement, run/PASS, commit.

### Task 5: Bot loop
**Files:** Create `loomian_bot/bot.py`, `loomian_bot/config.py`, `tests/test_bot.py`
**Consumes:** Tasks 1–4. **Produces:** `Config` dataclass (`party_size=6, target_level=55, unknown_timeout_s=25, human=True, session_minutes=0`) with `load(path)/save(path)` JSON; `Bot(grab, mouse, templates, config, clock, ocr=read_levels)`; `Bot.step() -> str` (action label); `Bot.running`, `Bot.stop_reason`.
Rules: REASSIGN→click No; EVOLVING/IN_BATTLE→wait; TEXT→click arrow; MOVE_LIST→click Mega Punch only if same position as previous frame; BATTLE_MENU→click Fight only if stable; after TEXT/IN_BATTLE frames run OCR at most every 3 s and set `target_hit`; OVERWORLD→stop if `target_hit`, else click trainer; trainer missing 3 times or UNKNOWN past timeout → stop + beep; session timer → stop.
- [ ] Tests with fake grab/mouse/clock: reassign frame → one click in No area; evolving frame → no click; unstable move list (two frames, moved) → no click then click; unknown frames for 26 fake seconds → `running is False`, reason mentions "unrecognised"; `target_hit` + overworld frame → stops without clicking.
- [ ] Run/FAIL, implement, run/PASS, commit.

### Task 6: Window, capture tool, packaging
**Files:** Create `loomian_bot/gui.py`, `run.py`, `requirements.txt`, `start.bat`, `README.md`
- GUI: Start/Stop, status line + log, Human-like checkbox, party size / target level / session minutes fields, "Capture template" (pick name from dropdown → full-screen screenshot overlay → drag box → saves to `templates/<name>.png`), "Test detection" (classify current screen once, print state). Bot runs in a thread; F8 via pynput stops it.
- [ ] Verify: `python -c "import loomian_bot.gui"` imports with tkinter available; full pytest suite passes; zip contains run.py, start.bat, templates, README. Commit.
