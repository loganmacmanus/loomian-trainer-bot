# Loomian Trainer Bot App Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the working trainer bot into a standalone, custom-themed Windows app (`Loomian Trainer Bot.exe`) with move-by-name, pause/resume, stats + history, Discord alerts and a watchdog, kept in a GitHub repo.

**Architecture:** The engine (`loomian_bot/`) stays a pure, injectable, testable loop. New engine modules (`moves`, `stats`, `history`, `notify`, `watchdog`) plug into `Bot` through constructor arguments and an `on_event` callback. A pywebview window renders `ui/` (HTML/CSS/JS) and talks to `loomian_bot/api.py`, which owns the bot thread and pushes state to the page. PyInstaller packs it all, with a portable Tesseract inside, and GitHub Actions builds it on version tags.

**Tech Stack:** Python 3.12, OpenCV, numpy, mss, pyautogui, pynput, pytesseract, pywebview 5 (Edge WebView2), SQLite (stdlib), urllib (stdlib) for Discord, PyInstaller 6, GitHub Actions (windows-latest).

**Spec:** `docs/superpowers/specs/2026-11-26-trainer-bot-app-design.md` (builds on `docs/superpowers/specs/2026-11-16-loomian-trainer-bot-design.md`)

## Global Constraints
- All existing safety rules hold, and their tests keep passing: never click evolution Cancel; never Yes on "reassign its moves?"; never click the trainer mid-battle; stop and alert on anything unrecognised.
- No secrets or personal data in the repo or the exe. The webhook URL, settings, history and screenshots live only in the data folder `Loomian Trainer Bot data` next to the exe. That folder is in `.gitignore`.
- Data folder location: next to the exe when frozen (`sys.frozen`), next to `run.py` when run from source.
- Hotkeys: F7 pause/resume, F8 stop.
- The Discord webhook is optional. Sending never blocks the bot loop and never raises into it.
- Watchdog freeze threshold: 90 s with no screen change while running and not paused.
- History autosave: every 5 minutes and at session end.
- Auto-heal is dropped (2026-11-26). Do not build or mention it in the UI.
- Theme: night forest trail (dark blue-green, glowing purple accents, fireflies). Art is original Canva output: no game logo, no Loomian sprites.
- Window front end is pywebview. If WebView2 is missing, show a message box with https://developer.microsoft.com/microsoft-edge/webview2/ and exit cleanly.
- Python code must stay importable on Linux for tests: Windows-only imports go inside functions.

## Review Focus
1. Discord webhook URL wrong, offline or rate-limited (HTTP 429): the bot keeps running, a single log line says the alert failed, and no exception escapes (Task 4 test `test_send_failure_never_raises`).
2. The move-name OCR misreads one letter ("Mega Punh"): fuzzy matching still picks the right button, and an unrelated name is never clicked (Task 1 tests `test_fuzzy_name_match`, `test_no_match_returns_none`).
3. Paused for longer than the 25 s unknown timeout or the 90 s freeze threshold: nothing fires while paused or right after resuming (Task 2 `test_pause_freezes_timers`, Task 5 `test_watchdog_ignores_paused_time`).
4. history.db locked or corrupt, or the data folder read-only: the app still starts and runs. The Stats page shows "history unavailable" (Task 3 `test_corrupt_db_is_moved_aside`).
5. The page closes while the bot runs (window X): the bot stops, the mouse button is released, and the session is saved to history (Task 6 `test_close_stops_bot_and_saves_session`).

---

### Task 1: Move by name
**Files:** Create `loomian_bot/moves.py`, `tests/test_moves.py`, template `loomian_bot/templates/move_cancel.png` (crop the move list's Cancel button from `tests/frames/move_list.png`). Modify `loomian_bot/states.py` (MOVE_LIST detected by `move_cancel`, returns that Match), `loomian_bot/bot.py` (MOVE_LIST target comes from `find_move`), `loomian_bot/config.py` (`move_name: str = "Mega Punch"`).
**Interfaces — Produces:**
- `read_move_buttons(screen, cancel: Match) -> list[tuple[str, Match]]`: OCR of the move buttons near the Cancel button.
- `best_move(buttons, name, min_ratio=0.75) -> Match | None`: uses `difflib.SequenceMatcher` and is case-insensitive.
- `find_move(screen, cancel, name, templates_dir) -> Match | None`: OCR first, then the fallback template `templates/move_<slug>.png`, then the bundled `mega_punch` template when the name is "Mega Punch".
- `slug(name) -> str`: `"Mega Punch" -> "mega_punch"`.
- [ ] Tests:
  - `test_fuzzy_name_match`: `best_move([("Mega Punh", A), ("Rest", B)], "Mega Punch") is A`.
  - `test_no_match_returns_none`: `best_move([("Rest", B), ("Wait", C)], "Mega Punch") is None`.
  - `test_move_list_detected_by_cancel`: the real move_list frame gives `State.MOVE_LIST`.
  - The existing move-list tests still pass.
  - `test_find_move_mega_punch_real_frame`: clicks inside the Mega Punch box on the real frame. This passes with OCR, or with the template fallback when Tesseract is absent.
  - `test_bot_stops_when_move_not_found`: reason contains the move name.
- [ ] RED, implement, GREEN, full suite, commit.

### Task 2: Pause/resume and session stats events
**Files:** Create `loomian_bot/stats.py`, `tests/test_stats.py`. Modify `loomian_bot/bot.py`, `loomian_bot/levels.py` (add `parse_xp(text) -> list[int]` and `read_xp(screen) -> list[int]` from the "+N XP" lines, same region as `read_levels`), and `tests/test_bot.py`.
**Interfaces — Produces:**
- `Bot.pause()`, `Bot.resume()`, `Bot.paused: bool`.
- `Bot(..., on_event=None)`: `on_event(kind: str, data: dict)` with kinds `"state"`, `"click"`, `"fight_started"`, `"fight_won"`, `"levels"`, `"xp"`, `"stopped"`, `"paused"`, `"resumed"`.
- `SessionStats` dataclass with fields `started_at: float`, `ended_at: float|None`, `fights: int`, `levels_first: list[int]`, `levels_last: list[int]`, `xp_gained: int`, `xp_unknown: int`, `stop_reason: str|None`. Methods: `apply(kind, data, now)`, `levels_gained() -> int`, `per_hour(value, now) -> float`.
**Rules:**
- While paused, `step()` returns `"wait:paused"` and does no grab, click or OCR.
- On resume, the unknown timer, overworld dwell and stuck counters reset.
- A fight is won when OVERWORLD is reached after a `fight_started` with no stop in between.
- `"xp"` events come from the same throttled OCR pass as levels. Each XP-panel reading counts once per fight (dedupe by fight number).
- [ ] Tests:
  - `test_pause_freezes_timers`: pause, then 60 fake seconds of UNKNOWN, then resume. The bot is still running and has made no clicks.
  - `test_pause_returns_wait`.
  - `test_fight_counted_once`.
  - `test_parse_xp`: `parse_xp("LV31 +1045 XP\nLevel Up! +1,045 XP") == [1045, 1045]`.
  - `test_session_stats_rates`: 6 fights in 30 fake minutes gives 12.0 per hour.
- [ ] RED, implement, GREEN, commit.

### Task 3: Session history (SQLite)
**Files:** Create `loomian_bot/history.py`, `tests/test_history.py`.
**Interfaces — Produces:**
- `History(path)` with methods:
  - `save(stats: SessionStats, session_id: int|None) -> int` (upsert)
  - `recent(limit=50) -> list[dict]`
  - `totals() -> dict` (keys `sessions`, `fights`, `levels_gained`, `xp_gained`, `hours`)
- The `available` attribute is False if the db can't be opened.
- Table `sessions(id INTEGER PRIMARY KEY, started_at REAL, ended_at REAL, fights INT, levels_gained INT, xp_gained INT, stop_reason TEXT)`.
- [ ] Tests:
  - `test_save_and_recent_roundtrip`.
  - `test_upsert_same_session`.
  - `test_corrupt_db_is_moved_aside`: a garbage file is renamed to `history.db.bad-<timestamp>` and a fresh db works.
  - `test_unwritable_dir_sets_unavailable`: no exception.
- [ ] RED, implement, GREEN, commit.

### Task 4: Discord alerts
**Files:** Create `loomian_bot/notify.py`, `tests/test_notify.py`.
**Interfaces — Produces:**
- `Notifier(webhook_url: str|None, send=None, log=print)`. `send(url, payload: dict, png: bytes|None)` is injectable; the default uses urllib with a multipart upload when `png` is set.
- `notify(title: str, message: str, screenshot=None) -> None` queues the message to one background thread.
- `test() -> tuple[bool, str]` sends synchronously for the Settings Test button.
- Empty or None URL is a no-op.
- Only `https://discord.com/api/webhooks/` and `https://discordapp.com/api/webhooks/` URLs are accepted. Anything else logs "webhook URL not recognised".
- Repeat suppression: identical title+message within 60 s is sent once.
- [ ] Tests:
  - `test_send_failure_never_raises`: the fake send raises; `notify` returns, a log line is written, and the thread survives.
  - `test_rejects_non_discord_url`.
  - `test_duplicate_suppressed`.
  - `test_empty_url_noop`.
  - `test_payload_shape`: payload has `content` containing title and message, and username `"Loomian Trainer Bot"`.
- [ ] RED, implement, GREEN, commit.

### Task 5: Watchdog and one-shot recovery
**Files:** Create `loomian_bot/watchdog.py`, `tests/test_watchdog.py`. Modify `loomian_bot/bot.py`.
**Interfaces — Produces:**
- `Watchdog(freeze_s=90.0, window_check=None, ocr_text=None)`.
- `check(screen, now, paused) -> str|None` returns a reason or None.
  - Freeze: a downscaled 64x36 gray frame whose mean abs diff from the last differing frame stays under 1.0 for ≥ freeze_s.
  - Window: `window_check()` returns False, meaning no top-level window titled exactly "Roblox". The default implementation uses ctypes EnumWindows on Windows and always returns True elsewhere.
  - Disconnect: `ocr_text(center crop)` contains "disconnected", "error code" or "lost connection", case-insensitive. Checked at most every 10 s, and only on UNKNOWN frames.
- `Bot(..., watchdog=None)`: a watchdog reason halts with `"watchdog: <reason>"` and emits `"watchdog"`.
- Recovery before the unknown-timeout halt:
  - At 50% of `unknown_timeout_s`, press Esc once via `mouse.key("esc")`. Add `key(name)` to `Mouse`, `SafeMouse` and the fakes.
  - At 75%, click an empty point once: 50% width, 12% height.
  - Each recovery fires once per unknown stretch.
- [ ] Tests:
  - `test_freeze_detected_after_90s`.
  - `test_small_changes_reset_freeze`.
  - `test_watchdog_ignores_paused_time`.
  - `test_missing_window_reason`.
  - `test_disconnect_text_reason`.
  - `test_recovery_esc_then_click_then_halt`: exactly one Esc and one click, then halt.
  - `test_recovery_never_during_evolving`.
- [ ] RED, implement, GREEN, commit.

### Task 6: App bridge (api.py) and launcher; retire the Tk window
**Files:** Create `loomian_bot/api.py`, `loomian_bot/paths.py`, `tests/test_api.py`. Modify `run.py` and `requirements.txt` (add `pywebview>=5,<6`). Delete `loomian_bot/gui.py` and `tests/test_gui.py`. Keep `app.py` helpers (settings, templates, build_bot, describe_detection).
**Interfaces — Produces:**
- `paths.data_dir() -> Path`: `<exe dir>/Loomian Trainer Bot data` when frozen, else `<repo>/Loomian Trainer Bot data`. Created on demand.
- `paths.resource(rel) -> Path`: `sys._MEIPASS` when frozen.
- `class Api` (its public methods are exposed to JS via pywebview `js_api`):
  - `get_state() -> dict` with keys `status` (`"stopped"|"running"|"paused"`), `stop_reason`, `state`, `fights`, `levels`, `runtime_s`, `fights_per_hour`, `xp_per_hour`, `log` (last 200 lines), `thumb` (data-URL JPEG ≤ 480 px wide, outlined detection box, or None), `spot`, `ocr_ok`.
  - `start() -> dict`, `pause_toggle() -> dict`, `stop() -> dict`.
  - `get_settings() -> dict`, `save_settings(d: dict) -> dict` (validated; errors come back as `{"ok": False, "error": ...}`).
  - `set_trainer_spot(fx: float, fy: float)`.
  - `screenshot_for_setup() -> dict` (`{"img": dataURL, "w": int, "h": int}` after a 3 s delay).
  - `save_template(name, box)`, `test_detection() -> list[str]`, `test_discord() -> dict`, `history() -> dict` (recent + totals + available), `reset_templates()`, `templates() -> list[dict]` (name, hint).
  - `shutdown()`: stops the bot, joins ≤1.5 s, saves the session.
- Hotkeys F7/F8 via pynput are registered in `run.py` and call `api.pause_toggle()` / `api.stop()`.
- `run.py`: `make_dpi_aware()`, then build `Api`, then `webview.create_window("Loomian Trainer Bot", paths.resource("ui/index.html"), js_api=api, width=1180, height=760, min_size=(980, 640), background_color="#0b1a1f")`, with `api.shutdown` on the closing event. A missing WebView2 or a pywebview import error shows a ctypes MessageBox with the link, then exits 1.
- [ ] Tests (no window; the bot uses fakes through an injectable `bot_factory`):
  - `test_start_pause_stop_cycle`.
  - `test_get_state_shape` (all keys present).
  - `test_save_settings_validation` (target 0 rejected; webhook stored).
  - `test_close_stops_bot_and_saves_session`.
  - `test_data_dir_frozen_vs_source` (monkeypatch `sys.frozen`/`sys.executable`).
  - `test_webhook_not_in_repo_files`: `.gitignore` contains the data folder name.
  - `test_thumb_is_small_jpeg`.
- [ ] RED, implement, GREEN, commit.

### Task 7: Themed front end
**Files:** Create `ui/index.html`, `ui/app.css`, `ui/app.js`, `ui/assets/` (placeholder SVG art until Task 8 swaps in the Canva PNGs: `bg.png`, `banner.png`, `logo.png`), `tests/test_ui_static.py`.
**Content:**
- Sidebar: Run / Setup / Stats / Settings.
- **Run page:**
  - Big round Start button that becomes Pause/Resume, plus a Stop button.
  - Status badge: green running, amber paused, red stopped.
  - Fights won, run time, rates, the party levels list (bars to 55), the live view `<img>`, and the log.
- **Setup page:**
  - "Set trainer spot": calls `screenshot_for_setup`, shows the image, and records the click point as fractions.
  - Move name input (default Mega Punch).
  - Template list with "Capture": drag a box on the screenshot and call `save_template`.
  - "Test detection" output.
- **Stats page:** inline-SVG bar chart of fights/hour and XP/hour per recent session, a totals card, and "history unavailable" when `available` is false.
- **Settings page:**
  - All Config fields, monitor, Discord webhook and Test button, and the "screenshot with alerts" toggle.
  - Ban-risk note.
- Polls `pywebview.api.get_state()` every 500 ms.
- Firefly CSS animation, disabled while running.
- No external network resources: fonts are system fonts, and nothing is loaded from a CDN.
- [ ] Tests (static, no browser):
  - Every `pywebview.api.<name>` called in app.js exists on `Api`.
  - index.html references only files that exist under `ui/`.
  - No `http://` or `https://` URLs in ui/ except the WebView2 help link and the Discord docs link.
- [ ] Manual check: `python run.py` under xvfb with a GTK/Qt pywebview backend if available, otherwise render `ui/index.html` with a stub `pywebview.api` in a headless browser and screenshot each page. Read the screenshots.
- [ ] Commit.

### Task 8 (controller): Canva art
- Use the Canva connector (`generate-design` / `generate-image` / `export-design`) to make original art:
  - A 1600x1000 night-forest background (dark blue-green woods, glowing purple flowers, fireflies, no characters).
  - A 1200x240 header banner with the text "Loomian Trainer Bot".
  - A 512x512 app logo/icon (an original glowing disc-and-fist emblem, purple/teal).
- Export as PNG into `ui/assets/`. Convert the logo to `ui/assets/icon.ico` (Pillow, sizes 16–256).
- Get the art approved before it goes into a release.

### Task 9: Packaging, CI and README
**Files:** Create `packaging/LoomianTrainerBot.spec`, `Build exe.bat`, `.github/workflows/build.yml`, `VERSION` (`1.0.0`), `THIRD_PARTY_NOTICES.txt`. Modify `loomian_bot/levels.py` (bundled Tesseract first: `paths.resource("tesseract/tesseract.exe")` with `TESSDATA_PREFIX` set), `README.md`, `.gitignore` (data folder, dist/, build/, *.spec build output, `assets/recording.mp4`).
- PyInstaller onefile, windowed, icon `ui/assets/icon.ico`. Data: `ui/`, `loomian_bot/templates/`, and `tesseract/` (the folder copied from a Tesseract install: `tesseract.exe`, its DLLs, `tessdata/eng.traineddata` only).
- `Build exe.bat`:
  - Finds Python 3.12 or 3.13 (`py -3.12`, then `py -3.13`) and creates `.build-venv`.
  - Installs requirements and pyinstaller.
  - Copies Tesseract from `C:\Program Files\Tesseract-OCR`. If it's missing, prints the install link and pauses.
  - Runs pyinstaller and opens `dist\`.
- Workflow, on push of tags `v*` and on manual dispatch, runs on windows-latest:
  - setup-python 3.12, pip install, `choco install tesseract -y`.
  - Copy the Tesseract folder into `tesseract/`.
  - Run pytest (skip anything needing a display) and pyinstaller.
  - Upload `Loomian Trainer Bot.exe` as a release asset with softprops/action-gh-release@v2.
- [ ] Tests:
  - `test_bundled_tesseract_preferred` (monkeypatch frozen + resource path).
  - `test_spec_lists_data_dirs` (parse the spec text).
  - `test_version_file`.
- [ ] README rewritten for the exe:
  - Download it from the Release, or build it with `Build exe.bat`.
  - First-run checklist, hotkeys, Discord webhook how-to, data folder, ban-risk note.
- [ ] Commit.

### Task 10 (controller): Repo push and first release
- The owner creates the empty repo `loomian-trainer-bot` on GitHub.
- Controller attaches it with `add_repo` (push access), adds the remote, and pushes `main` (merge the build branch with the owner's OK), then the tag `v1.0.0`.
- Confirm the Actions run builds the exe and attaches it to the release. Download it and check it.

### Task 11 (controller): Handoff guide
- Write `HANDOFF.md` in the repo. It covers:
  - What the app does, the repo layout and module responsibilities.
  - How detection works (templates, priority order, thresholds, OCR) and how to add a new screen (capture, threshold check against video frames, a test, priority slot).
  - The safety rules and why they exist.
  - How to build and release (tag → Actions → Release), where data lives, and known limits.
  - A reusable "how to build the next screen-reading game bot like this" playbook: record a video first, extract frames, cut templates, test against every frame, fail-safe defaults, pause/stop hotkeys, an exe + private repo flow.
- Mirror a short version into the README's "For developers" section.
