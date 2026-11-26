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

