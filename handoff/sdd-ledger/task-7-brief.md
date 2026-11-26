### Task 7: Themed front end
**Files:** Create `ui/index.html`, `ui/app.css`, `ui/app.js`, `ui/assets/` (placeholder SVG art until Task 8 swaps in the Canva PNGs: `bg.png`, `banner.png`, `logo.png`), `tests/test_ui_static.py`.
**Content:**
- Sidebar: Run / Setup / Stats / Settings.
- **Run page:**
  - Big round Start button that becomes Pause/Resume, plus a Stop button.
  - Status badge: green running, amber paused, red stopped.
  - Fights won, run time, rates, the party levels list (bars to 55), the live view `<img>`, and the log.
- **Setup page:**
  - "Set trainer spot": calls `screenshot_for_setup`, shows the image, and records the click point as fractions.
  - Move name input (default Mega Punch).
  - Template list with "Capture": drag a box on the screenshot and call `save_template`.
  - "Test detection" output.
- **Stats page:** inline-SVG bar chart of fights/hour and XP/hour per recent session, a totals card, and "history unavailable" when `available` is false.
- **Settings page:**
  - All Config fields, monitor, Discord webhook and Test button, and the "screenshot with alerts" toggle.
  - Ban-risk note.
- Polls `pywebview.api.get_state()` every 500 ms.
- Firefly CSS animation, disabled while running.
- No external network resources: fonts are system fonts, and nothing is loaded from a CDN.
- [ ] Tests (static, no browser):
  - Every `pywebview.api.<name>` called in app.js exists on `Api`.
  - index.html references only files that exist under `ui/`.
  - No `http://` or `https://` URLs in ui/ except the WebView2 help link and the Discord docs link.
- [ ] Manual check: `python run.py` under xvfb with a GTK/Qt pywebview backend if available, otherwise render `ui/index.html` with a stub `pywebview.api` in a headless browser and screenshot each page. Read the screenshots.
- [ ] Commit.

