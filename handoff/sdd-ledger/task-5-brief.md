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

