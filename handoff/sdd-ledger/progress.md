# SDD ledger — plan: docs/superpowers/plans/2026-11-26-trainer-bot-app.md
Spec: docs/superpowers/specs/2026-11-26-trainer-bot-app-design.md (approved; auto-heal dropped). Branch app-build off build-bot at 7be427f.
Controller-only tasks: 8 (Canva art), 10 (GitHub push; Logan creates repo; gh token in container invalid → use add_repo), 11 (HANDOFF.md).

## Pre-flight
| Tasks | Shared | Finding |
|---|---|---|
| 1↔2,5 | bot.py | three tasks modify Bot; run strictly sequentially, each brief lists prior constructor args |
| 5↔6 | Mouse.key | Task 5 adds key(); Task 6 SafeMouse must forward it |
| 2↔6 | on_event kinds | api consumes event kinds defined in Task 2 + "watchdog" from Task 5 |
| 6↔7 | Api method names | Task 7 static test checks JS calls exist on Api |
| 9 | levels.py bundled tesseract | uses paths.resource from Task 6 |
Ruling: Logan said "use the past screenshots and video" — implementers may use tests/frames and assets/recording.mp4 for any new template/test — cost: none.

## Progress
Task 1: STOPPED mid-task by Logan (switching PCs) — tests RED, move_cancel.png cut, committed as wip. See HANDOFF-RESUME.md.
