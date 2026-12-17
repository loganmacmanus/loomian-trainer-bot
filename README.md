## ⚠️ WARNING: FOR TESTING AND EDUCATIONAL PURPOSES ONLY

**Using this bot breaks Roblox's Terms of Use. Your Roblox account can be permanently banned.** This repository is shared to show the computer-vision and automation techniques. It is not an invitation to use it on a live account. You use it entirely at your own risk; the author accepts no responsibility for bans, lost progress or anything else.

---

# Loomian Trainer Bot

A Windows app that fights the same trainer in Loomian Legacy (Roblox) over and over so your party levels up while you're away. It looks at the screen and clicks the mouse. It never touches the game's memory or network traffic.

It ships as one file, **`Loomian Trainer Bot.exe`**. You don't need to install Python or Tesseract.

## What it does each loop

- **Overworld** (recognised by the "All Discs" button): it clicks the trainer at the spot you saved. If the trainer has shifted a little, it tries small offsets around that spot and remembers whichever click started the fight.
- **Battle**: it clicks **Fight**, then the move you picked **by name** (Mega Punch by default). It reads the move buttons with OCR, and falls back to a picture of the move if OCR can't read them.
- It clicks through text boxes (the ones with the small red triangle).
- After each faint it reads the party levels and the "+N XP" lines from the panel on the left. Once every party member is at the target level (55 by default), it stops.
- It answers the prompts safely:
  - Evolution: waits, and **never** clicks Cancel.
  - "Reassign its moves?": always **No**.
  - "Will you switch Loomians?": always **No**.
  - "Wanna see my cool Loomians again?" (the rematch): **Yes**. This is the only Yes it ever clicks.
  - "Mastery Progress" panel: clicks **OK**.
- If a screen isn't recognised, it presses Esc once, then clicks an empty spot once. If the screen still isn't recognised after 25 seconds, it stops. It won't guess.
- **Watchdog**: it stops and alerts you if the screen freezes for 90 seconds, the Roblox window closes, or Roblox shows a disconnect message. It also saves a screenshot.

## Getting the app

- **Download it**: open this GitHub repo, go to **Releases**, and download `Loomian Trainer Bot.exe` from the newest release. Put it in its own folder, for example `Documents\Loomian Trainer Bot\`.
- **Or build it yourself**: double-click `Build exe.bat` in this folder. It needs Python 3.12 or newer and Tesseract installed, and only for the build. The finished exe is in `dist\`.

The first time you open it, Windows SmartScreen may say "Windows protected your PC", because the exe isn't code-signed. Click **More info**, then **Run anyway**.

The window uses Microsoft Edge WebView2, which is built into Windows 11. If it's missing, the app shows a message with the download link (https://developer.microsoft.com/microsoft-edge/webview2/).

## First run checklist

1. Run Roblox **maximised** on your main monitor (monitor 1). You can pick another monitor in Settings.
2. Stand next to the trainer and set the camera the way you want it.
3. **Setup → Set trainer spot.** Switch to Roblox within 3 seconds. When the screenshot appears, click the middle of the trainer's body. Don't move the camera after this.
4. **Setup → Move**: type the move's name exactly as it appears on the move list, for example `Mega Punch`.
5. **Setup → Test detection** on three screens: the overworld, the battle menu (Fight button) and the move list. Check that each result names the right screen, and that the move is "found".
6. **Settings**: check party size (7 for a full party) and target level.
7. **Run → Start.** The window minimises. Switch to Roblox (Alt+Tab) and leave the mouse alone. Watch one whole battle before you walk away.

When the bot stops, the window comes back and the log says why.

## Hotkeys and stopping

| Key | What it does |
|---|---|
| **F7** | Pause / resume. Works while Roblox is in front. While paused, nothing is clicked and the timers stop. |
| **F8** | Stop. |
| Mouse pushed hard into any corner of monitor 1 | Emergency stop, in case the keys don't work. It takes effect at the bot's next mouse move, so hold it there for a moment. |

The Start/Pause button and the Stop button in the window do the same things.

## Pages

- **Run**: Start/Pause/Stop, status (green = running, amber = paused, red = stopped), fights won, run time, fights per hour, XP per hour, each party member's level, a live picture of what the bot sees (with the detected button outlined) and the log.
- **Setup**: trainer spot, move name, test detection, and the pictures the bot looks for (with **Capture** to replace one).
- **Stats**: every session (start, length, fights, levels, XP, why it stopped), charts of fights per hour and XP per hour, and all-time totals.
- **Settings**: party size, target level, move, monitor, session limit, breaks, unrecognised-screen timeout, human-like mouse, and Discord alerts.

## Discord alerts (optional)

Get a Discord message when the bot stops on its own, reaches the target, or the watchdog fires:

1. In Discord, open your channel's settings, then **Integrations → Webhooks → New Webhook → Copy Webhook URL**.
2. In the app, open **Settings**, paste the URL into **Webhook URL**, and press **Send a test message**.
3. Optionally tick **Attach a screenshot to alerts**.

Stopping the bot yourself (Stop, F8, closing the window) doesn't send an alert. The webhook URL is stored only in your data folder. It is never in the exe or the repo.

## Where your data lives

Everything personal is kept in a **`Loomian Trainer Bot data`** folder next to the exe. **Settings → Open data folder** opens it.

| File | What it is |
|---|---|
| `settings.json` | your settings, including the Discord webhook |
| `templates\` | the pictures the bot matches; your captures replace the shipped ones here |
| `history.db` | the session history behind the Stats page |
| `screenshots\` | screenshots saved by the watchdog |

To move the app to another PC, copy the exe together with this folder. Deleting the folder resets everything.

## If a screen isn't recognised

The bot finds buttons by comparing the screen with small pictures ("templates"), cut from a 1920x1008 recording. They are matched at several sizes. If your screen looks different (another resolution, other graphics settings), some might not match:

1. Get the game to the screen that isn't recognised.
2. **Setup → Test detection**, then switch to Roblox. The result lists the screen it thinks it's on, which pictures it found, and the levels it read.
3. Find the missing picture in the list and press **Capture**. Switch to Roblox. When the screenshot appears, drag a box around what the hint describes.
4. Run **Test detection** again.

**Reset all pictures** puts the shipped ones back. If OCR can't read your move's name, capture `move_<your move>` (it's first in the list) around the move's name on its button.

## Troubleshooting

- **"trainer spot not set"**: do Setup → Set trainer spot.
- **"trainer not responding"**: the camera or your character moved. Put them back, then set the trainer spot again.
- **"can't find the move ... on the move list"**: check the spelling in Setup → Move, run Test detection on the move list, or capture the `move_...` picture.
- **Clicks don't register**: run Roblox and the app the same way (both normal, or both as administrator), and keep Roblox focused.
- **Display scaling** (125%, 150%) is handled automatically.
- **"history unavailable"** on Stats: the history file couldn't be opened. The bot still runs. A damaged file is renamed to `history.db.bad-<date>` and a fresh one is started.

## Risk

Automating Roblox breaks Roblox's Terms of Use, and the account you use can be banned. The human-like mouse mode lowers that risk but doesn't remove it. Use an alt account, not one you care about, and don't leave the bot running for days.

## For developers

Run from source (Python 3.12+ and Tesseract installed):

```
pip install -r requirements-dev.txt
python run.py          # opens the window
python -m pytest -q    # the test suite (no window or game needed)
```

- `loomian_bot/`: the engine. `states.py` recognises screens, `bot.py` is the loop, `moves.py` picks the move by name, `levels.py` does OCR, `watchdog.py`, `stats.py`, `history.py` and `notify.py` hold the extras, and `api.py` is the bridge to the window.
- `ui/`: the window (HTML/CSS/JS, shown by pywebview).
- `packaging/` and `Build exe.bat`: the PyInstaller build. `.github/workflows/build.yml` builds the exe and attaches it to a Release whenever a `v*` tag is pushed.
- `tests/frames/`: real game screenshots that every detection change is tested against.

**HANDOFF.md** is the full developer guide: how detection works, how to add a screen, the safety rules, how to release, and a playbook for building the next bot like this one.
