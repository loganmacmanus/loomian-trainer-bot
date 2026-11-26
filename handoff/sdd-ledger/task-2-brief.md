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

