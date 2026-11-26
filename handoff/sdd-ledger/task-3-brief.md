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

