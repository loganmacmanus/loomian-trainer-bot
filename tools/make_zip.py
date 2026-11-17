"""Build dist/loomian-bot.zip: everything Logan needs, nothing he doesn't.

Usage: python tools/make_zip.py [output.zip]
"""
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOP = "loomian-bot"
FILES = ("run.py", "start.bat", "README.md", "requirements.txt")


def package_files():
    files = [ROOT / f for f in FILES]
    files += sorted((ROOT / "loomian_bot").glob("*.py"))
    files += sorted((ROOT / "loomian_bot" / "templates").glob("*.png"))
    return files


def build(out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in package_files():
            z.write(f, f"{TOP}/{f.relative_to(ROOT).as_posix()}")
    return out


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / "loomian-bot.zip"
    print(build(out))
