# Loomian Trainer Bot: developer handoff

Read this first if you're picking the project up, whether you're a person or a new Claude chat. Part 1 explains this app. Part 2 is a playbook for building the next screen-reading game bot the same way.

---

# Part 1: this app

## What it is

A Windows app (`Loomian Trainer Bot.exe`) that levels a Loomian Legacy party by rematching one trainer, forever, until every party member reaches a target level. It works only from screenshots and mouse clicks. The user starts it, switches to Roblox, and walks away. It stops by itself when the target is reached, when anything looks wrong, or when the user presses F8.

## Repo layout

```
run.py                     entry point: DPI awareness, Api, pywebview window, F7/F8 hotkeys
loomian_bot/
  vision.py                find_template(): multi-scale OpenCV template matching -> Match
  states.py                classify(screen) -> (State, Match): which screen is this, what to click
  bot.py                   Bot: the observe -> decide -> click loop, with every safety rule
  moves.py                 find_move(): pick the move button by name (OCR, then template)
  levels.py                OCR: party levels and "+N XP" lines; finds the bundled Tesseract
  human.py                 Mouse: Bezier mouse paths, jitter, delays, key presses
  capture.py               ScreenGrabber (mss) and make_dpi_aware()
  config.py                Config dataclass (party size, target, move name, trainer spot...)
  stats.py                 SessionStats: turns bot events into fights/hour and XP/hour
  history.py               History: SQLite session log (history.db), never raises
  notify.py                Notifier: Discord webhook alerts on a background thread
  watchdog.py              Watchdog: frozen screen, Roblox window gone, disconnect text
  app.py                   window-free helpers: settings files, template folder, build_bot()
  api.py                   Api: everything the window can call (pywebview js_api)
  paths.py                 data_dir() and resource(): source vs frozen-exe paths
  templates/*.png          shipped template pictures (cut from a 1920x1008 recording)
ui/                        the window: index.html, app.css, app.js, assets/ (Canva art)
tests/                     pytest suite; tests/frames/*.png are real labelled game frames
tools/
  make_templates.py        re-cuts templates and test frames from assets/recording.mp4
  copy_tesseract.py        copies just the Tesseract files the exe needs into tesseract/
packaging/                 PyInstaller spec and the exe's version resource
Build exe.bat              local build -> dist\Loomian Trainer Bot.exe
.github/workflows/build.yml  CI build on v* tags -> GitHub Release asset
docs/superpowers/          the original design specs and implementation plans
```

## How the pieces talk

```
pywebview window (ui/app.js)
   |  pywebview.api.<method>()   every 500 ms: get_state()
   v
Api (api.py) --owns--> bot thread: Bot.run()
   |                        |  grab -> classify -> act -> OCR, ~3 times a second
   |   on_event(kind, data) |
   +<-----------------------+   "state", "click", "fight_started", "fight_won",
   |                            "levels", "xp", "paused", "resumed", "stopped",
   |                            "watchdog", "recover"
   +--> SessionStats --> History (history.db, autosaved every 5 min and at the end)
   +--> Notifier (Discord) when the bot stops by itself
```

- The **engine never imports the window**. `Bot` takes everything injectable (grab, mouse, classify, ocr, clock, sleep, on_event), so the whole loop runs in tests with fakes.
- **Api keeps all its state in `_private` attributes.** pywebview exposes every public attribute to JavaScript and walks into nested objects. A public reference to the window or the bot would recurse or leak. `test_only_methods_are_public` guards this.
- The page only calls methods that exist on `Api`. `tests/test_ui_static.py` checks every `pywebview.api.x()` call in app.js.

## How detection works

1. **Templates.** Each screen is recognised by a small picture cut from a real recording (1920x1008). `vision.find_template` runs OpenCV `TM_CCOEFF_NORMED` on grayscale at several scales.
2. **Speed.** `states._find` searches a quarter-resolution screen over scales 0.5 to 1.7 first. It keeps the best 3 scales, then verifies at full resolution in a small window. The scale that worked is cached, so the next frame tries it first.
3. **Thresholds.** Every template has a threshold in `states.THRESHOLDS`, measured over the whole recording: the true-match score and the best false-match score are written next to each one. Thresholds sit between the two, with margin.
4. **Priority order** (first match wins, in `classify`):
   REASSIGN → SWITCH_PROMPT → REMATCH → MASTERY → EVOLVING → TEXT → MOVE_LIST → BATTLE_MENU → IN_BATTLE → OVERWORLD → UNKNOWN.
   Prompts come first because they appear on top of other screens.
5. **Yes/No boxes** look the same, so the question text decides: "reassign its moves" → No, "Wanna see my cool Loomians" → Yes, the blue switch box → No, and **any other question → UNKNOWN (no click)**.
6. **Colour checks** cover what grayscale can't: the text arrow must be red on white (`_red_on_white`).
7. **OCR** (Tesseract, bundled in the exe):
   - Levels: several threshold/psm passes vote on the "Lv NN" readings (`levels.read_levels`).
   - XP: a teal colour mask, then "+N XP" (`levels.read_xp`).
   - Move names: a white-text mask around the move list's Cancel button, words grouped into names, then a fuzzy match (`moves.py`, difflib ratio ≥ 0.75).
   - Disconnects: the middle of the screen, only on unrecognised frames, at most every 10 s.
8. **Trainer.** No picture of the trainer works reliably (camera zoom and lighting change it). The user saves a **trainer spot** as screen fractions. The bot tries 13 offsets around it, and learns whichever click starts a fight.

### Adding a new screen

1. **Get frames.** Record a video of the screen (OBS, 1080p) or take screenshots. Save a labelled frame to `tests/frames/<name>.png`.
2. **Cut the template.** Pick something unique and stable on that screen: a button label, not scenery. Add a crop to `tools/make_templates.py`, or capture it in the app (Setup → Capture, then copy it from the data folder into `loomian_bot/templates/`).
3. **Measure the threshold.** Score the template against every frame in `tests/frames/` (and the video, if you have it):
   ```python
   from loomian_bot.vision import find_template
   for frame in frames: print(name, find_template(frame, tmpl, threshold=-1).score)
   ```
   Set the threshold between the true score (usually ≥ 0.95) and the best false score, and write both in the comment.
4. **Wire it in.** Add the name to `TEMPLATE_NAMES`, the `Templates` dataclass, `THRESHOLDS` and `app.TEMPLATE_HINTS`. Add a `State` and a slot in `classify`'s order, putting overlays before the screens they sit on. Then teach `Bot._act` what to do: click, wait, or never click.
5. **Test it.** Add a case to `tests/test_states.py` CASES (the frame → state + click box), plus an "absent in every other frame" test like `test_move_cancel_absent_in_other_frames`.
6. Run `python -m pytest -q`. Every test must pass.

## Safety rules (and why)

These are the "anti-goals": breaking one is a failure even if the bot "works". Each has tests.

| Rule | Why | Where |
|---|---|---|
| Never click Cancel during an evolution | It would stop the evolution, which can't be redone. | `EVOLVING` returns no match; `test_evolving_never_clicks`, `test_recovery_never_during_evolving` |
| Never Yes on "reassign its moves?" | Yes opens a move-replacement flow that could delete the attack move. | `REASSIGN` → No band |
| Yes only on the rematch question | An unknown Yes/No could be anything (selling, releasing). | unknown question → `UNKNOWN`, no click |
| Never click the trainer mid-battle | Clicks land on battle buttons. | trainer clicks only from settled `OVERWORLD` (3 frames, 1.5 s) |
| Click panels only once they hold still | Buttons slide in; an early click misses or hits the wrong button. | `NEEDS_STABLE`, `STABLE_PX` |
| Stop after 6 clicks with no effect | Something's wrong; repeated clicking makes it worse. | `STUCK_CLICKS` |
| Stop on anything unrecognised (25 s) | Guessing on an unknown screen is how accounts lose items. | `unknown_timeout_s`. One Esc and one empty-spot click are tried first. |
| Move not found → stop and name it | Clicking a guessed button could use the wrong move. | `MOVE_MISSES` |
| Pause freezes every timer | Resuming must never instantly trip a timeout. | `Bot.resume()` resets them; `Watchdog.reset()` |
| A failing alert or listener never stops the bot | Discord or the window must not crash the loop. | `Bot._emit`, `Notifier` |
| Never exit between mouse-down and mouse-up | A held mouse button breaks Roblox input. | `Api.shutdown` joins the bot thread for ≤ 1.5 s |
| No secrets in the repo or exe | The webhook URL is a password for the channel. | data folder + `.gitignore`; `test_gitignore_keeps_private_and_build_files_out` |

## Building and releasing

- **Locally:** double-click `Build exe.bat`. It makes `.build-venv`, installs the requirements and PyInstaller, copies Tesseract from `C:\Program Files\Tesseract-OCR` (only the exe, the DLLs it loads and `eng.traineddata`, with their DWARF debug data stripped: `libtesseract-5.dll` goes from 101 MB to 3 MB), and builds `dist\Loomian Trainer Bot.exe`.
- **Release:**
  1. Bump `VERSION` and both version spots in `packaging/version_info.txt`. `test_version_file` checks they match.
  2. Commit, then `git tag v1.0.1` and `git push origin main v1.0.1`.
  3. GitHub Actions (`Build exe` workflow) installs Tesseract, runs the tests, builds the exe and attaches it to a new Release for that tag. Watch it in the repo's **Actions** tab.
  4. You can also run it by hand from the Actions tab ("Run workflow"). Run on `main`, the exe is a downloadable workflow artifact. Run on the tag (`gh workflow run build.yml --ref v1.0.1`), it also attaches the exe to that tag's Release. Use that if a tag push doesn't start a build (this happened for v1.0.0, which was released by hand with `gh release create`).
  5. GitHub stores the asset as `Loomian.Trainer.Bot.exe` (it swaps spaces for dots). Renaming the downloaded file back is optional; the app doesn't care what it's called.
- **Keeping secrets out:** the repo is public, so anyone can download the exe from Releases. Never commit the data folder or paste a webhook URL into an issue or commit. Dependabot security alerts are on.
- **Data folder:** `Loomian Trainer Bot data` next to the exe (or next to `run.py` from source). It holds settings.json, templates/, history.db and screenshots/.

## Known limits

- The trainer spot assumes the camera doesn't move. If it does, the bot stops with "trainer not responding".
- The templates were cut at 1920x1008. Other resolutions usually match through multi-scale search. If one doesn't, recapture it in Setup.
- The recovery Esc can open the Roblox menu if no game menu was open. The bot then stops on the unknown screen anyway, and the menu is left open.
- Disconnect detection relies on OCR of Roblox's dialog text. A new dialog wording would fall back to the 25 s unknown-screen stop.
- XP is best effort. A fight whose "+N XP" lines can't be read counts as "XP unknown", not 0.
- The exe isn't code-signed, so SmartScreen warns on first run.
- Size and startup (1.0.1): the exe is about 72 MB, unpacks about 180 MB to a temp folder each launch, and opens in about 5.5 s. Most of what's left is OpenCV (`cv2.pyd`, 90 MB unpacked) and WebView2 starting. The spec drops PyInstaller's duplicate top-level copy of Tesseract's DLLs, OpenCV's ffmpeg DLL and unused PIL image formats. Stripping removes UB Mannheim's signature from the Tesseract DLLs (any edit would); Windows loads them normally.
- CPU (1.0.1): the bot thread and the Tesseract processes run below normal priority, so Roblox comes first. The window and the F7/F8 hotkey hook stay at normal priority (Windows drops a keyboard hook that answers too slowly). Level OCR gives up after 2 passes that read no "Lv" text, instead of running all 6.
- Auto-heal was dropped (2026-11-26). Don't add it without new screenshots of the HP, energy and item screens, and new tests.

## Facts about the game worth knowing

- The overworld is recognised by the "All Discs" button.
- Example setup: a party of 7 Loomians with Ragoon (Mega Punch) in the lead and a target level of 55.
- The move list's Cancel button sits where the battle menu's Run button is. The two are told apart by the template (false score ≤ 0.65).
- Move names are white with a dark outline. Sub-labels ("Brawler", "EC 40") are smaller and are filtered out by height.

---

# Part 2: playbook for the next bot like this

This is how this bot was built, written as steps you can repeat for any "watch the screen, click the right thing" game bot.

## 1. Record first, code second

- Record 2 to 5 minutes of yourself doing the loop by hand, at your normal resolution (OBS, 1080p, 30 fps). Include the rare screens too: level-ups, evolutions, prompts, errors.
- Take full-resolution screenshots of anything rare that the video missed.
- Write down every screen you see and what a human does on each one. That list becomes your `State` enum and your `_act` rules.

## 2. Extract labelled frames

- Pull one frame per screen with ffmpeg (`ffmpeg -ss 33.0 -i rec.mp4 -frames:v 1 move_list.png`). Save them in `tests/frames/`, named after the screen.
- Put the timestamps in a script (`tools/make_templates.py`), so the frames and templates can be re-cut later.

## 3. Cut templates from stable, unique things

- Use button labels and fixed UI, never scenery, characters or anything animated.
- Keep each template small, but unique on its screen.
- Where two screens look alike (white Yes/No boxes), add a second template that tells them apart (the question text). Make an unknown variant mean "do nothing".

## 4. Test every template against every frame

- For each template, print its best score on every frame. The true screen should score ≥ 0.95, everything else far lower.
- Set the threshold between the two and write both numbers in a comment. This one step prevents most false clicks.
- Write tests: each frame → expected state and click box, and "this template is absent from every other frame".
- Test resized frames too (1600 and 1280 wide) to prove multi-scale works.

## 5. Make the loop fail-safe

- **Default to doing nothing.** UNKNOWN means wait, and after a timeout, stop.
- Wait for panels to stop sliding before clicking.
- Cool down between clicks. Stop after N clicks with no visible effect.
- Put the dangerous buttons (Cancel, Yes, Sell, Release) under explicit rules with their own tests.
- Make every external thing injectable (grab, mouse, clock, sleep, OCR) so the loop runs in tests with fake time.
- One bad frame must never kill the loop: catch exceptions per step, and stop after 5 in a row.

## 6. Give the user control

- **Hotkeys that work while the game is focused:** F7 pause, F8 stop (pynput). Keep pyautogui's corner failsafe on.
- Pausing must freeze every timer. Resuming restarts them fresh.
- Minimise the window on Start, and bring it back on stop with the reason.
- Show a live view of what the bot sees, with the detected box outlined. It's the fastest way to debug from a user's description.
- Add a "Test detection" button that lists the state, the templates seen and the OCR readings.
- Add "Capture template" so users can fix their own resolution without code.

## 7. Human-like input (optional but cheap)

- Bezier mouse paths with easing, a random point inside the central part of each button, and log-normal delays.
- Roblox can ignore clicks without a real relative mouse move first: send a 1-px `mouse_event` nudge.
- Call `SetProcessDpiAwareness(2)` before any capture, so screenshot pixels equal click pixels on scaled displays.

## 8. Ship it as an app

- Engine and window stay separate: a pure Python engine, plus an `Api` class the window calls (pywebview + HTML/CSS/JS). Keep all of `Api`'s state private.
- Keep user data in a folder next to the exe (`paths.data_dir()`), never inside it, and git-ignore that folder.
- Use PyInstaller onefile with the window files, templates and a trimmed Tesseract (walk `tesseract.exe`'s DLL imports with pefile instead of copying everything, and strip debug sections). Filter `a.binaries` in the spec to drop duplicates and DLLs you never load.
- Use a GitHub repo. A tag-triggered Actions workflow on `windows-latest` runs the tests, builds the exe and attaches it to a Release.
- Optional extras that paid off: a Discord webhook for "stopped" alerts, SQLite session history with rates, and a watchdog for a frozen screen, a missing window and disconnect text.

## 9. Order of work that worked

1. Record, then frames, then templates, then `vision` + `states` with tests (no clicking yet).
2. The `Bot` loop with fake grab, mouse and clock, plus all the safety tests.
3. A minimal window. Run it on the real game while watching, and fix what the recording missed.
4. Features one at a time, each with tests (move by name, pause, stats, alerts, watchdog).
5. The themed window, then packaging and CI, then this handoff.
