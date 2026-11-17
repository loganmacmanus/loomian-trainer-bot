# Loomian Legacy trainer bot

This bot fights the same trainer in Loomian Legacy over and over so your party levels up while you're away. It works by looking at the screen and clicking the mouse. It does not touch the game's memory or network traffic.

Each loop goes like this:

- In the overworld (recognised by the "All Discs" button), it clicks the trainer at the spot you set once. If he has shifted a little, it tries small offsets around that spot, and it remembers whichever click started the fight.
- In battle, it clicks **Fight** and then **Mega Punch**.
- It clicks through text boxes (the ones with the small red triangle).
- After each faint it reads the party levels from the XP panel on the left. Once every party member is at the target level (55 by default), it stops.
- During an evolution it waits. It never clicks **Cancel**.
- When asked "Would you like to reassign its moves?" it always clicks **No**, so Mega Punch stays where it is.
- When asked "Will you switch Loomians?" it always clicks **No**.
- It clicks **OK** on the "Mastery Progress" panel, wherever the OK button ends up.
- It clicks **Yes** for one question only: the trainer's "Wanna see my cool Loomians again?"
- If it sees a screen it doesn't recognise for about 25 seconds, it stops and beeps. It won't guess.

## One-time setup

1. **Install Python 3.10 or newer** from https://www.python.org/downloads/. On the first installer screen, tick **"Add python.exe to PATH"**. Python 3.12 or 3.13 is the safest choice.
2. **Install Tesseract** (it reads the level numbers) from https://github.com/UB-Mannheim/tesseract/wiki. Use the 64-bit installer and keep the default install folder (`C:\Program Files\Tesseract-OCR`). Without Tesseract the bot can still battle, but it can't tell when your party has reached level 55, so you'll have to stop it yourself.
3. **Unzip** the download somewhere, for example `Documents\loomian-bot`.
4. **Double-click `start.bat`.** The first time, it creates a private Python environment in a `.venv` folder and downloads the packages it needs, which takes a minute or two. After that it starts quickly.

`start.bat` opens a black console window and then the bot window. Keep the console open while the bot runs, because it shows errors if something goes wrong.

## How to use it

1. Run Roblox in **windowed-fullscreen** (maximised) on the monitor you pick in the bot window. Monitor 1 is your main screen.
2. Stand next to the trainer so he's visible on screen, and set the camera the way you want it. Then click **Set trainer spot**, switch to Roblox, and when the screenshot appears, click the middle of the trainer's body. Don't move the camera after this.
3. In the bot window, check the settings:
   - **Party size**: how many Loomians are in your party (7 for a full party).
   - **Target level**: the bot stops when every party member is at or above this level.
   - **Session minutes**: the bot stops after this long. 0 means no limit.
   - **Break every (min)**: the bot takes a 1 to 3 minute break this often. 0 means no breaks.
   - **Human-like mouse**: curved mouse movements, random click spots inside each button, and random pauses.
4. Click **Start**. The bot window minimises itself. Switch to Roblox (Alt+Tab) and leave the mouse alone.
5. When the bot stops, the window comes back and the log says why.

Your settings are saved in `settings.json` next to `start.bat`.

### Stopping it

- Press **F8** at any time, even while Roblox is in front.
- Or **push the mouse hard into a corner of your main monitor** (monitor 1; corners of other monitors don't count). This is pyautogui's built-in emergency stop, and it works even if F8 doesn't. It takes effect at the bot's next mouse action, so hold the mouse in the corner for a moment.
- Or click **Stop** in the bot window.

### First run checklist

Before leaving the bot alone for the first time:

1. Run **Test detection** on each screen and check the log names the right state: the overworld (next to the trainer), the battle menu (Fight button), and the move list (Mega Punch).
2. Press **Start** and confirm that one click on the trainer starts a fight.
3. Watch one full battle from start to finish before you walk away.

If the bot clicks the same thing 6 times and nothing changes, it stops and beeps, saying which button it was clicking.

## If a screen isn't recognised

The bot finds buttons by comparing the screen to small pictures ("templates"). The pictures that come with the bot were cut from a 1920x1008 recording. They are matched at several sizes, but if your screen looks different (another resolution, a different trainer, different graphics settings), some of them may not match. Here's how to fix that:

1. Get the game to the screen that isn't being recognised (for example, the battle menu).
2. Click **Test detection** and switch to Roblox within 3 seconds. The bot takes a screenshot and writes in the log which state it thinks it is in, which templates it found, and which levels it read.
3. If something wasn't found, pick that template in the dropdown and click **Capture template**. Switch to Roblox within 3 seconds. A frozen screenshot fills the screen. Drag a box around the thing described below and let go to save it. Esc or right-click cancels.
4. Run **Test detection** again to check it now works.

If detection fails everywhere at your resolution, recapture every template. **Reset templates** puts the original pictures back.

| Template | What to drag a box around |
|---|---|
| `mastery_title` | the words "Mastery Progress" at the top of the mastery panel |
| `mastery_ok` | the OK button on the mastery panel (just the button) |
| `overworld_ui` | the "All Discs" button at the bottom of the screen (just the button) |
| `trainer` | optional: the trainer's head and body only, no background. "Set trainer spot" is more reliable |
| `fight` | the Fight button in the battle menu (icon and label) |
| `mega_punch` | the "Mega Punch" move button (top right of the move list) |
| `battle_hud` | your lead's nameplate in battle (for example "Ragoon LV55") |
| `text_arrow` | the small red triangle in a text box, plus a little white around it |
| `evolve_cancel` | the blue Cancel button at the bottom right during an evolution (the bot only uses it to recognise the screen and never clicks it) |
| `reassign_box` | the whole white Yes/No box on the "reassign its moves?" prompt |
| `reassign_text` | the words "reassign its moves" in that prompt |
| `rematch_text` | the words "Wanna see my cool Loomians" in the trainer's rematch question |
| `switch_no` | the whole blue Yes/No box on the "Will you switch Loomians?" prompt |

Your captured pictures go in the `templates` folder next to `start.bat`.

## Troubleshooting

- **"Python 3.10 or newer was not found"**: install Python as in step 1, making sure "Add python.exe to PATH" is ticked. Then run `start.bat` again.
- **Package install fails**: check your internet connection. If it keeps failing, delete the `.venv` folder and install Python 3.12 or 3.13.
- **Windows display scaling** (125%, 150%, and so on) is handled automatically. You don't need to change it.
- **Clicks don't register in Roblox**: run Roblox and the bot the same way (both normal, or both as administrator), and keep Roblox as the focused window while the bot runs.
- **Wrong monitor**: change the Monitor number. 1 is your main screen.
- **"Tesseract not found" in the log**: install Tesseract (setup step 2) into its default folder, then restart the bot.
- **Tesseract installed but still "not found"**: the bot looks on PATH and in `C:\Program Files\Tesseract-OCR`, `C:\Program Files (x86)\Tesseract-OCR` and `%LOCALAPPDATA%\Programs\Tesseract-OCR`. If you installed it somewhere else, reinstall it to the default folder or add its folder to PATH. If you press Start without Tesseract, the bot asks whether to start anyway.
- **It stops with "trainer spot not set"**: click **Set trainer spot**, switch to Roblox, and when the screenshot appears click the middle of the trainer's body.
- **It stops with "trainer not responding"**: the camera or your character moved, so the trainer isn't near the saved spot any more. Put things back, then **Set trainer spot** again. Don't rotate or zoom the camera while the bot runs.

## Risk

Automating Roblox breaks Roblox's Terms of Use, and the account you use can be banned. The human-like mode lowers that risk but doesn't remove it. Use an alt account, not one you care about.
