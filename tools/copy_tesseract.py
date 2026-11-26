"""Copy the parts of a Tesseract install the exe needs into ./tesseract.

Copies tesseract.exe, the DLLs next to it, tessdata/eng.traineddata and the licence.
Used by "Build exe.bat" and the GitHub Actions build.

Usage: python tools/copy_tesseract.py ["C:\\Program Files\\Tesseract-OCR"]
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = Path(r"C:\Program Files\Tesseract-OCR")
OUT = ROOT / "tesseract"
INSTALL_URL = "https://github.com/UB-Mannheim/tesseract/wiki"


def needed_dlls(src: Path) -> list:
    """DLLs in the install that tesseract.exe loads, directly or through other DLLs.

    The install also ships training tools (pango, cairo, ICU, ...) the bot never runs.
    Falls back to every DLL if pefile (installed with PyInstaller) is missing.
    """
    local = {f.name.lower(): f for f in src.glob("*.dll")}
    try:
        import pefile
    except ImportError:
        return sorted(local.values())
    need, todo = {}, [src / "tesseract.exe"]
    while todo:
        pe = pefile.PE(str(todo.pop()), fast_load=True)
        pe.parse_data_directories(directories=[
            pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
            pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"]])
        entries = list(getattr(pe, "DIRECTORY_ENTRY_IMPORT", [])) + list(
            getattr(pe, "DIRECTORY_ENTRY_DELAY_IMPORT", []))
        for entry in entries:
            name = entry.dll.decode("ascii", "replace").lower()
            if name in local and name not in need:
                need[name] = local[name]
                todo.append(local[name])
        pe.close()
    return sorted(need.values())


def copy(src: Path, out: Path = OUT) -> int:
    exe = src / "tesseract.exe"
    lang = src / "tessdata" / "eng.traineddata"
    if not exe.is_file() or not lang.is_file():
        raise FileNotFoundError(f"no Tesseract with English data in {src}")
    if out.exists():
        shutil.rmtree(out)
    (out / "tessdata").mkdir(parents=True)
    n = 0
    for f in [exe, *needed_dlls(src)]:
        shutil.copy2(f, out / f.name)
        n += 1
    shutil.copy2(lang, out / "tessdata" / "eng.traineddata")
    for name in ("LICENSE", "LICENSE.txt", "COPYING", "doc/LICENSE"):
        lic = src / name
        if lic.is_file():
            shutil.copy2(lic, out / "LICENSE-tesseract.txt")
            break
    return n + 1


def main(argv) -> int:
    src = Path(argv[1]) if len(argv) > 1 else DEFAULT
    try:
        n = copy(src)
    except FileNotFoundError as e:
        print(f"{e}.\nInstall Tesseract (64-bit) from {INSTALL_URL} and run this again.")
        return 1
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file()) / 1e6
    print(f"copied {n} files ({size:.0f} MB) into {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
