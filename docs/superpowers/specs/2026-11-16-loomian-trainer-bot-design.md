# Loomian Legacy trainer auto-battler: design

Status: approved by Logan 2026-11-16.

## Intent
Logan wants to level his whole party to 55 by repeatedly fighting the same trainer in Loomian Legacy (Roblox, PC) without sitting there. His lead, Ragoon (Lv55), one-shots the trainer's Loomians with Mega Punch. The other party members gain XP from each kill and level up.

## Goals
- Small Python desktop window (Start / Stop / settings) that plays the loop below on its own.
- Detect screen state by looking at the screen: template matching for buttons and prompts, OCR only for level numbers.
- Stop by itself when every party member reads Lv55 or higher.
- Stop and beep on any screen it doesn't recognise, rather than guess.
- Optional "human-like" mode: curved mouse paths, random click offsets inside each button, random delays, a session timer with breaks.

## Non-goals
- Walking to or finding trainers. Logan stands in place; the trainer stays at the same screen spot.
- Any game injection, memory reading or network tampering. Screen capture and mouse clicks only.
- Guaranteeing it avoids detection. Automating Roblox games breaks Roblox's rules; an alt account is safer.

## Anti-goals (a failure even if it "works")
- Clicking Cancel during an evolution.
- Replacing Ragoon's Mega Punch with a newly learned move, or reordering his moves.
- Clicking blindly through a screen it doesn't recognise.

## What the video showed (1920x1008 recording)
- Overworld: trainer stands to the right of Ragoon. Clicking the trainer starts a fight ("Mark would like to battle!").
- Battle menu: Fight / Items / Run / Loomians. The buttons slide in, so detection must wait until they stop moving.
- Clicking Fight opens the move list: Mega Punch (top right), Spare, Wait, Rest, Dark Surge, Sharpen, Cancel. Mega Punch is the one-shot move.
- A banner at the bottom shows battle text ("Ragoon used Mega Punch!", "The opposing X fainted!").
- After each opposing Loomian faints, a left-side panel lists every party member with its level and "+XP", "Level Up!", "New Move!".
- Moves learned appear as plain text boxes ("Cubali learned the move ..."). Text boxes with a small red triangle need a click to advance.
- Logan's screenshot: after a new move the game asks "Would you like to reassign its moves?" with a Yes / No box on the right. The bot clicks No.
- Mega Punch sits top-right of the move list. Confirmed in three separate fights in the video, and Logan confirms it is always there.
- The trainer is NOT always at the same screen spot (the camera moves and he shifts a little), so the bot must find him each time.
- Logan clicks with the mouse.
- Evolution: "What? X is evolving!" text, a purple animation with a Cancel button bottom-right, a white flash, then "Congratulations! ..." and "... learned how to ..." text boxes with red triangles.
- After the last fight: trainer dialogue with a red triangle, then back to the overworld.

## Approaches considered
- A. Template matching only. Simple and reliable, but cannot read levels, so it would need a manual stop or a battle count.
- B. OCR for everything. Flexible but needs an install and misreads stylised text.
- C. Template matching for buttons and prompts, OCR only for the level numbers in the left-side XP panel. **Chosen by Logan's request for a stop at level 55; this is my recommendation.** Reading the panel that already appears after each fight means no extra trips into the party menu.

## Design
One loop, about once a second: grab screenshot, check known screens in priority order, act, repeat.
1. "Would you like to reassign its moves?" prompt: click No. Checked first on every screen, because it can also appear during or right after an evolution (Logan confirmed). This check runs first, every loop, including while an evolution is in progress (Logan says the prompt can appear during evolution too), so the evolution wait below never blocks it.
2. Evolution screen (Cancel button present): do nothing, wait. Never click Cancel.
3. Text box with red triangle: click to advance.
4. Move list open: click Mega Punch (matched by its name image, not by slot).
5. Battle menu: click Fight.
6. XP panel visible: OCR the level numbers; if all >= 55, stop.
7. Overworld: find the trainer by matching his picture (several sizes) and click him. If he can't be found, retry a few times, then stop and beep. The last good position is a fallback only.
8. Anything else: wait up to a short timeout, then stop and beep.

Human-like mode wraps every click. A panic hotkey stops the bot instantly.

Setup: a "capture reference image" tool in the window saves the button and prompt images at the user's own resolution, including a picture of the trainer. Requires Python, OpenCV, pyautogui, mss and Tesseract.

## Left to the builder
Window layout, file structure, OCR tuning, exact timings and thresholds.

## Open questions for Logan
- None blocking. If saying No to "reassign its moves?" leads to a further confirmation screen, the bot will stop and beep on it the first time and Logan can send a screenshot.
