"""Where things live, from source or inside the PyInstaller exe.

- resource(rel): files shipped with the app (ui/, templates, bundled Tesseract).
  Inside the exe they are unpacked to sys._MEIPASS.
- data_dir(): the user's own files (settings, templates, history, screenshots), in a
  "Loomian Trainer Bot data" folder next to the exe (or next to run.py from source).
  Never committed and never inside the exe.
"""
import sys
from pathlib import Path

DATA_DIR_NAME = "Loomian Trainer Bot data"
REPO_ROOT = Path(__file__).resolve().parents[1]


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_dir() -> Path:
    """Folder holding the exe (frozen) or the repo (from source)."""
    if frozen():
        return Path(sys.executable).resolve().parent
    return REPO_ROOT


def data_dir(create: bool = True) -> Path:
    d = app_dir() / DATA_DIR_NAME
    if create:
        d.mkdir(parents=True, exist_ok=True)
    return d


def resource(rel: str) -> Path:
    base = getattr(sys, "_MEIPASS", None) if frozen() else None
    return Path(base) / rel if base else REPO_ROOT / rel
