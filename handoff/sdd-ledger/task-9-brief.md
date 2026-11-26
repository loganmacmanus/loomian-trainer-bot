### Task 9: Packaging, CI and README
**Files:** Create `packaging/LoomianTrainerBot.spec`, `Build exe.bat`, `.github/workflows/build.yml`, `VERSION` (`1.0.0`), `THIRD_PARTY_NOTICES.txt`. Modify `loomian_bot/levels.py` (bundled Tesseract first: `paths.resource("tesseract/tesseract.exe")` with `TESSDATA_PREFIX` set), `README.md`, `.gitignore` (data folder, dist/, build/, *.spec build output, `assets/recording.mp4`).
- PyInstaller onefile, windowed, icon `ui/assets/icon.ico`. Data: `ui/`, `loomian_bot/templates/`, and `tesseract/` (the folder copied from a Tesseract install: `tesseract.exe`, its DLLs, `tessdata/eng.traineddata` only).
- `Build exe.bat`:
  - Finds Python 3.12 or 3.13 (`py -3.12`, then `py -3.13`) and creates `.build-venv`.
  - Installs requirements and pyinstaller.
  - Copies Tesseract from `C:\Program Files\Tesseract-OCR`. If it's missing, prints the install link and pauses.
  - Runs pyinstaller and opens `dist\`.
- Workflow, on push of tags `v*` and on manual dispatch, runs on windows-latest:
  - setup-python 3.12, pip install, `choco install tesseract -y`.
  - Copy the Tesseract folder into `tesseract/`.
  - Run pytest (skip anything needing a display) and pyinstaller.
  - Upload `Loomian Trainer Bot.exe` as a release asset with softprops/action-gh-release@v2.
- [ ] Tests:
  - `test_bundled_tesseract_preferred` (monkeypatch frozen + resource path).
  - `test_spec_lists_data_dirs` (parse the spec text).
  - `test_version_file`.
- [ ] README rewritten for the exe:
  - Download it from the private Release, or build it with `Build exe.bat`.
  - First-run checklist, hotkeys, Discord webhook how-to, data folder, ban-risk note.
- [ ] Commit.

