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


def _is_debug_section(name: bytes) -> bool:
    # MinGW keeps DWARF in sections named .debug_* (or "/N", a long name in the string table)
    name = name.rstrip(b"\0")
    return name.startswith(b".debug") or name.startswith(b"/")


def strip_debug(path: Path) -> int:
    """Remove trailing DWARF debug sections and the COFF symbol table from a MinGW PE file,
    like `strip --strip-debug`. Returns bytes saved; 0 (file untouched) if anything about
    the layout is unusual or pefile is missing."""
    try:
        import pefile
    except ImportError:
        return 0
    data = path.read_bytes()
    try:
        pe = pefile.PE(data=data, fast_load=True)
    except pefile.PEFormatError:
        return 0
    secs = pe.sections
    first = next((i for i, s in enumerate(secs) if _is_debug_section(s.Name)), None)
    if first is None or first == 0:
        return 0
    keep, drop = secs[:first], secs[first:]
    if not all(_is_debug_section(s.Name) for s in drop):
        return 0                                  # code/data after a debug section: leave it
    cut = min(s.PointerToRawData for s in drop if s.SizeOfRawData)
    kept_end = max(s.PointerToRawData + s.SizeOfRawData for s in keep)
    dirs = pe.OPTIONAL_HEADER.DATA_DIRECTORY
    security = dirs[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_SECURITY"]]
    debug = dirs[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DEBUG"]]
    drop_va = min(s.VirtualAddress for s in drop)
    # The Authenticode signature (a file offset, at the very end) can't survive any edit, so
    # it is dropped with the debug data; Windows loads unsigned DLLs normally.
    if (cut < kept_end or (security.Size and security.VirtualAddress < cut)
            or (debug.Size and debug.VirtualAddress >= drop_va)
            or 0 < pe.FILE_HEADER.PointerToSymbolTable < cut):
        return 0
    security.VirtualAddress = security.Size = 0
    last = keep[-1]
    align = pe.OPTIONAL_HEADER.SectionAlignment
    size = last.VirtualAddress + max(last.Misc_VirtualSize, last.SizeOfRawData)
    pe.OPTIONAL_HEADER.SizeOfImage = (size + align - 1) // align * align
    pe.FILE_HEADER.NumberOfSections = len(keep)
    pe.FILE_HEADER.PointerToSymbolTable = 0
    pe.FILE_HEADER.NumberOfSymbols = 0
    out = bytearray(pe.write()[:cut])
    hdr = drop[0].get_file_offset()
    out[hdr:hdr + 40 * len(drop)] = bytes(40 * len(drop))   # blank the dropped headers
    check = pefile.PE(data=bytes(out), fast_load=True)
    check.OPTIONAL_HEADER.CheckSum = check.generate_checksum()
    path.write_bytes(check.write())
    return len(data) - path.stat().st_size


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
        try:
            strip_debug(out / f.name)   # the UB Mannheim build ships ~100 MB of debug info
        except Exception as e:          # never fatal: the file just stays bigger
            print(f"could not strip {f.name}: {e}")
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
