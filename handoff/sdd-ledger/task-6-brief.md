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

