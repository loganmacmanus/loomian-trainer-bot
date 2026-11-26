# HANDOFF: resume the Loomian Trainer Bot app build

**Read this first if you are a new Claude chat picking up this project.** Logan stopped the
previous chat on 2026-11-26 (~4:05 pm ET) to switch PCs. Everything needed is in this folder.

## Where things are
- **This folder** is the full git repo (history included, `.git/`). Logan wants it to live on
  his current PC in a folder named **`loomian legacy trainer leveling up bot`**.
- **Current branch: `app-build`.** Other branches:
  - `build-bot`: the finished, working bot through the Mastery fix (commit `911cc1b`).
  - `main`: the original docs.
- **Specs and plans:**
  - `docs/superpowers/specs/2026-11-16-loomian-trainer-bot-design.md`: the original bot.
  - `docs/superpowers/specs/2026-11-26-trainer-bot-app-design.md`: **the current project.**
    Approved by Logan. Auto-heal has been DROPPED.
  - `docs/superpowers/plans/2026-11-26-trainer-bot-app.md`: **the implementation plan.**
    11 tasks.
- **Progress ledger:** `handoff/sdd-ledger/progress.md`, with the task briefs next to it. To
  resume with the subagent-driven skill, copy it back to
  `.superpowers/sdd/2026-11-26-trainer-bot-app/` (run the skill's `sdd-workspace` script on
  the plan to get that path).
- **Canva art:** `handoff/canva-art/` holds small previews only. The full-size originals are in
  Logan's Canva account:
  - Night-forest background: media id `MAHcDepWYww`, 2720x1536.
    https://www.canva.com/M/MAHcDepWYww
  - App logo/icon (glowing disc with fist): media id `MAHcDccWum8`, 2048x2048.
    https://www.canva.com/M/MAHcDccWum8
  - Download them full size (Canva → Download PNG) into `ui/assets/bg.png` and
    `ui/assets/logo.png`. The cloud sandbox couldn't reach media.canva.com, so do this through
    the PC or Claude in Chrome. A banner hasn't been made yet; the plan's Task 8 lists it.
- **Not included (too big):** `assets/recording.mp4`, Logan's 114 s gameplay recording, 235 MB.
  The useful frames are already saved in `tests/frames/`. If a new template needs the video,
  ask Logan for it.

## Status of each plan task
| Task | What | Status |
|---|---|---|
| 1 | Move by name | **IN PROGRESS.** The tests are written and fail (RED). The `move_cancel.png` template was cut. No implementation yet. Commit "wip: task 1 tests" on `app-build`. Next: write `loomian_bot/moves.py`, wire it into states/bot/config, and get to GREEN. |
| 2 | Pause/resume + stats events | not started |
| 3 | Session history (SQLite) | not started |
| 4 | Discord alerts | not started |
| 5 | Watchdog + recovery | not started |
| 6 | api.py + pywebview launcher; delete the Tk gui | not started |
| 7 | Themed HTML/CSS/JS front end | not started |
| 8 | Canva art | background + logo DONE in Canva (above); banner and .ico not done |
| 9 | PyInstaller exe, bundled Tesseract, GitHub Actions, README | not started |
| 10 | Private GitHub repo + first release | Logan creates an empty private repo `loomian-trainer-bot`. **Use Claude in Chrome for the GitHub steps** (Logan asked). The cloud sandbox's `gh` token is invalid. |
| 11 | HANDOFF.md developer guide + a "how to build the next bot like this" playbook | not started. Logan wants it thorough. |

The tasks run in order. Each brief in `handoff/sdd-ledger/` holds that task's exact requirements.
Logan picked **subagent-driven** execution: one fresh implementer per task, then a reviewer,
then a whole-branch review at the end.

## Logan's decisions (don't re-ask)
- A separate app from his Gamma Hunter app. Gamma Hunter lives in its own "gamma hunting bot"
  folder and repo `loganmacmanus/gamma-hunter-updates`. Don't touch it.
- Features: stats + live view, Discord webhook alerts, F7 pause/resume (F8 stop), pick the move
  by name, watchdog with alerts and screenshots, session history with fights/hour and XP/hour.
  **No auto-heal.**
- Window: pywebview (HTML/CSS) with a "night forest trail" theme. The Canva art is original: no
  game logo, no Loomian sprites.
- Ship as one `Loomian Trainer Bot.exe` with Tesseract bundled. Data goes in a
  `Loomian Trainer Bot data` folder next to the exe and is never committed.
- "Use the past screenshots and video": `tests/frames/` and the recording are fair game for
  templates and tests.
- At the end:
  - Do the GitHub setup thoroughly and explain it in plain language.
  - Write a handoff and playbook for future bots like this.
  - Put everything in the `loomian legacy trainer leveling up bot` folder on his PC.

## Facts about the game/bot worth knowing
- The overworld is detected by the "All Discs" button. The trainer is clicked at a saved
  "trainer spot", trying 13 offsets around it and learning whichever one starts a fight. The
  trainer's picture failed whenever the camera zoom or lighting changed.
- Yes/No boxes are told apart by their question text:
  - "reassign its moves?" gets No.
  - "Wanna see my cool Loomians again?" (the rematch) gets Yes.
  - "Will you switch Loomians?" (blue box) gets No.
  - Any unknown question: no click.
- The Mastery Progress panel gets its OK button clicked, wherever the button is.
- Logan's party is 7 Loomians and the target level is 55. The lead is Ragoon with Mega Punch.
- His PCs: "round-2" (user `logma`, now shut down; the old bot copy is in
  `Downloads\loomian-bot\loomian-bot\loomian-bot`) and "loganspc" (the current one).
  Python 3.15 is on round-2; the plan's exe build uses Python 3.12 or 3.13.

## Run the tests
```
python -m pytest -q     # 189 passed on build-bot; on app-build the Task 1 tests fail until moves.py exists
```
