# PyInstaller spec: one windowed exe, "Loomian Trainer Bot.exe".
# Build with "Build exe.bat" (local) or .github/workflows/build.yml (CI).
# Run from the repo root: pyinstaller --noconfirm packaging/LoomianTrainerBot.spec
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

# (source folder, folder inside the exe). tesseract/ is copied in by the build script:
# tesseract.exe, its DLLs and tessdata/eng.traineddata only.
DATA_DIRS = [
    ("ui", "ui"),
    ("loomian_bot/templates", "loomian_bot/templates"),
    ("tesseract", "tesseract"),
]

datas = []
for src, dst in DATA_DIRS:
    full = os.path.join(ROOT, src)
    if not os.path.isdir(full):
        raise SystemExit(f"missing folder for the exe: {src}")
    datas.append((full, dst))

a = Analysis(
    [os.path.join(ROOT, "run.py")],
    pathex=[ROOT],
    datas=datas,
    hiddenimports=["webview.platforms.edgechromium", "webview.platforms.winforms",
                   "pynput.keyboard._win32", "pynput.mouse._win32"],
    # PIL is needed (pytesseract), but not its optional image formats; they load lazily.
    excludes=["tkinter", "matplotlib", "pytest", "IPython",
              "PIL._avif", "PIL.AvifImagePlugin", "PIL._webp", "PIL.WebPImagePlugin",
              "PIL._imagingcms", "PIL.ImageCms"],
    noarchive=False,
)

# Size: PyInstaller also copies the DLLs of tesseract/ (bundled as data) to the top level,
# a second copy nothing loads; and OpenCV's ffmpeg video DLL is never used (no video).
TESS_DLLS = {f.lower() for f in os.listdir(os.path.join(ROOT, "tesseract"))
             if f.lower().endswith(".dll")}
DROP_BINARIES = ("opencv_videoio_ffmpeg",)


def keep(dest):
    d = dest.replace("\\", "/").lower()
    if "/" not in d and d in TESS_DLLS:
        return False
    return not any(k in d for k in DROP_BINARIES)


a.binaries = [b for b in a.binaries if keep(b[0])]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Loomian Trainer Bot",
    icon=os.path.join(ROOT, "ui", "assets", "icon.ico"),
    console=False,
    upx=False,
    version=os.path.join(ROOT, "packaging", "version_info.txt"),
)
