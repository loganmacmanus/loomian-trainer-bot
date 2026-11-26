# Loomian Trainer Bot app: design

Status: approved by Logan 2026-11-26; auto-heal dropped at his request. Builds on the working bot in this repo
(spec 2026-11-16-loomian-trainer-bot-design.md, commits through 911cc1b).

## Intent
Logan uses the trainer bot to level his whole party by rematching one trainer. He wants it
to feel like a real app: a single `Loomian Trainer Bot.exe` he can run without Python or a
console, a custom night-forest look made with Canva, more features, and the code kept in a
private GitHub repo. It stays separate from his Gamma Hunter app.

## Goals
1. Standalone Windows app: one .exe, no Python or Tesseract install needed.
2. Custom window themed "night forest trail" (dark blue-green woods, glowing purple flowers,
   fireflies), with original art made in Canva (no game logo, no Loomian sprites).
3. Features Logan picked:
   - Stats + live view: status, fights won, each party member's level, run time, and a small
     live picture of what the bot sees with the detected button outlined.
   - Discord alert (webhook) when the bot stops, reaches the target level, or the watchdog fires.
   - Pause/resume hotkey F7 (F8 still stops).
   - Pick the move by name from the window, not just Mega Punch.
   - Auto-heal + energy check: when the lead runs low on HP or energy, use a healing item,
     or stop and alert if none is set up.
   - Watchdog: notice a frozen screen, a closed Roblox window or a disconnect message, then save
     a screenshot, alert, and stop. It also clears simple stuck situations itself (see below).
   - Session history + rates: every session logged (start, end, fights, levels gained, XP
     gained, stop reason), shown on a Stats page with fights/hour and XP/hour charts.
4. Code in a new private repo, `loganmacmanus/loomian-trainer-bot`. Logan creates the repo.
   I push to it.

## Non-goals
- Walking to trainers, or rejoining the game after a disconnect: the bot can't walk back to the
  trainer, so a rejoin would leave it standing in the wrong place. The watchdog alerts instead.
- Signed in-app updates like Gamma Hunter (not asked for; can be added later).
- Changing Gamma Hunter.
- Hiding automation from Roblox. The ban risk note stays in the app and README.

## Anti-goals (a failure even if it "works")
- Any new feature clicking Cancel during an evolution, Yes on "reassign its moves?", or the
  trainer mid-battle. The existing safety rules and their tests must keep passing.
- Auto-heal using an item or clicking anything it isn't sure of. If a heal screen isn't
  recognised, it stops and alerts.
- The .exe or repo containing anything private (webhook URL, settings, Logan's screenshots of
  his account). Settings live in a data folder next to the exe, which is never committed.

## Approaches considered
- Window: **web-style window with pywebview (chosen by Logan)**. An HTML/CSS/JS front end in a
  native window, using Edge WebView2, which ships with Windows 11. Fully custom styling and
  animation. Alternative: CustomTkinter with Canva images, which is simpler but limited.
- Building the .exe:
  - **(my call)** PyInstaller, built by GitHub Actions on a Windows runner in the private repo
    each time a version tag is pushed. The .exe is attached to a private GitHub Release.
  - A `Build exe.bat` also builds it locally on Logan's PC.
  - Alternative: build only on his PC. That is fragile, because it depends on which Python is
    installed on which PC.
- Tesseract: **(my call)** a portable Tesseract plus the English language data bundled inside
  the .exe (Apache 2.0, licence notice included). Alternative: keep requiring an install, which
  adds a setup step.

## Design
### App structure
- `loomian_bot/` keeps the engine: vision, states, levels, human, bot, capture, config.
- A new `ui/` folder holds the front end: HTML, CSS, JS and the Canva art.
- A new `loomian_bot/api.py` is the bridge between the window and the bot:
  - It exposes start, pause, stop, set trainer spot, capture template, test detection, and
    settings read/write.
  - It pushes status, stats, log lines and the live thumbnail to the page about twice a second.
- The bot still runs in a worker thread.
- `run.py` sets up DPI awareness and opens the window.
- Pages:
  - **Run:** a big Start/Pause/Stop button, a status badge, fights won, a party levels list,
    run time, the live view and the log.
  - **Setup:** set trainer spot, choose the move, capture templates, test detection.
  - **Stats:** the current session plus history charts.
  - **Settings:** party size, target level, session timer, breaks, human-like mouse, monitor,
    Discord webhook with a Test button, auto-heal options.
- Data folder `Loomian Trainer Bot data` next to the exe holds settings.json, templates/,
  history.db (SQLite) and watchdog screenshots.

### Move by name
- The move list is recognised by a picture of its Cancel button instead of Mega Punch.
- When the list is open, OCR reads the four move buttons. The bot clicks the one whose text is
  closest to the chosen name.
- If OCR can't find a match, it falls back to a template captured for that move. If both fail,
  it stops and alerts. Mega Punch stays the default.

### Pause/resume
- F7, or the Pause button, holds the loop without clicking. Resuming continues where it left off.
- While paused, the "unrecognised screen" timer and the watchdog are suspended.

### Stats and history
- A fight counts when a trainer click is followed by a battle that ends back in the overworld.
- Party levels come from the existing XP-panel OCR. XP gained comes from OCR of the "+N XP" lines.
- Each session writes one row to SQLite when it ends (or every 5 minutes, so a crash loses little).

### Discord alerts
- An optional webhook URL in Settings.
- Messages are sent on stop (with the reason), on reaching the target, on a watchdog event, and
  on an auto-heal failure. A screenshot can be attached (Settings toggle, default off).
- Sending happens in a background thread and never blocks the bot.

### Watchdog
- Triggers:
  - The screen hasn't changed at all for 90 s while running and not paused.
  - The Roblox window is gone.
  - A Roblox disconnect or error dialog is detected.
  - The bot has stopped itself for any reason.
- Action: save a screenshot to the data folder, send the Discord alert, stop.
- Auto-recovery, tried once before stopping on an "unrecognised screen":
  - Press Esc once if a game menu is open.
  - Click an empty area once if a text box is waiting.
  - Then keep watching.

### Auto-heal + energy check
Needs captures from Logan (see open questions). Planned behaviour:
- Read the lead's HP bar and the chosen move's energy from the battle screen.
- Below a set threshold, open Items, pick the configured healing item by name (OCR), and use it
  on the lead.
- If any step's screen isn't recognised, stop and alert.

### Look
- Canva makes the background art (night forest trail), a header banner, the app logo and the
  .exe icon (exported as PNG, then converted to .ico).
- CSS supplies the theme:
  - Deep blue-green panels with glassy blur.
  - Purple glow accents.
  - Firefly particle animation, which switches off when the bot is running to save CPU.
  - Status colours: green for running, amber for paused, red for stopped.

### Robustness
The engine and its 189 tests are kept. New code gets tests. GUI logic sits in api.py so it can
be tested without a window.

## Decisions from the builder check (my calls, Logan can override)
- **Build order:** auto-heal is built last, once Logan's captures arrive. Everything else ships
  first. Until then the Auto-heal setting is shown as "needs setup" and does nothing.
- **Old window:** the Tkinter window (`gui.py`, `test_gui.py`) is replaced, not kept as a
  fallback. Its non-window helpers in `app.py` are reused by `api.py`.
- **Move list:** it is recognised by its Cancel button, cropped from `tests/frames/move_list.png`.
- **XP for the Stats page:** read from the "+N XP" lines in the XP panel (`tests/frames/xp_panel.png`
  shows them). This is best effort; if a line can't be read, that fight's XP counts as unknown
  instead of 0.
- **Watchdog disconnect check:**
  - OCR looks for the words "Disconnected", "Error Code" or "lost connection" in the middle of
    the screen.
  - "Roblox window gone" is checked by looking for a window titled "Roblox".
  - No sample screenshot is needed.
- **Canva art:** I make it with Logan's Canva connection. The app works with plain CSS styling
  until the art is approved, and the art is a drop-in swap.
- **No WebView2:** if WebView2 is missing (rare on Windows 11), the app shows a message with the
  Microsoft download link instead of crashing.

## Left to the builder
Exact layout and spacing, chart library (inline SVG or a small bundled JS chart), OCR tuning
for move names, PyInstaller spec details, and the GitHub Actions workflow details.

## Open questions for Logan
1. Auto-heal needs screenshots or a short video of: the battle screen when Ragoon's energy and
   HP are low, the Items menu in battle, choosing a healing item and using it on Ragoon, and
   whatever message appears when a move doesn't have enough energy. Which healing item should
   it use?
2. A screenshot of the move list where all four move names are readable, to tune the move-name
   reading.
