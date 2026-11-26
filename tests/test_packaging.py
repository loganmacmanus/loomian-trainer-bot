"""Packaging checks (plan Task 9): spec, version, bundled Tesseract, build scripts."""
import re
import sys
from pathlib import Path

from loomian_bot import levels, paths

ROOT = Path(__file__).resolve().parents[1]


def test_version_file():
    v = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    assert re.fullmatch(r"\d+\.\d+\.\d+", v)
    info = (ROOT / "packaging" / "version_info.txt").read_text(encoding="utf-8")
    assert f"'FileVersion', '{v}'" in info and f"'ProductVersion', '{v}'" in info
    nums = tuple(int(n) for n in v.split(".")) + (0,)
    assert f"filevers={nums}" in info and f"prodvers={nums}" in info


def test_spec_lists_data_dirs():
    spec = (ROOT / "packaging" / "LoomianTrainerBot.spec").read_text(encoding="utf-8")
    for src in ('("ui", "ui")', '("loomian_bot/templates", "loomian_bot/templates")',
                '("tesseract", "tesseract")'):
        assert src in spec, src
    assert 'name="Loomian Trainer Bot"' in spec
    assert "console=False" in spec
    assert "icon.ico" in spec and (ROOT / "ui" / "assets" / "icon.ico").is_file()


def test_bundled_tesseract_preferred(tmp_path, monkeypatch):
    pytesseract = levels.pytesseract
    if pytesseract is None:
        return
    mei = tmp_path / "mei"
    exe = mei / "tesseract" / "tesseract.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(mei), raising=False)
    monkeypatch.setattr(pytesseract.pytesseract, "tesseract_cmd", "tesseract")
    monkeypatch.delenv("TESSDATA_PREFIX", raising=False)
    assert paths.resource("tesseract/tesseract.exe") == exe
    assert levels.ocr_available()
    assert pytesseract.pytesseract.tesseract_cmd == str(exe)
    import os
    assert os.environ["TESSDATA_PREFIX"] == str(exe.parent / "tessdata")


def test_build_bat_is_crlf_and_uses_the_spec():
    data = (ROOT / "Build exe.bat").read_bytes()
    assert data.count(b"\n") == data.count(b"\r\n")
    text = data.decode("ascii")
    assert "packaging\\LoomianTrainerBot.spec" in text
    assert "tools\\copy_tesseract.py" in text


def test_workflow_builds_on_tags_and_attaches_exe():
    wf = (ROOT / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8")
    assert 'tags: ["v*"]' in wf and "windows-latest" in wf
    assert "softprops/action-gh-release@v2" in wf
    assert "dist/Loomian Trainer Bot.exe" in wf
    assert "copy_tesseract.py" in wf and "pytest" in wf


def test_gitignore_keeps_private_and_build_files_out():
    ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for entry in ("/Loomian Trainer Bot data/", "/dist/", "/build/", "/tesseract/",
                  "assets/recording.mp4", "/settings.json"):
        assert entry in ignore, entry


def test_copy_tesseract_copies_exe_dlls_and_english(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("copy_tesseract",
                                                  ROOT / "tools" / "copy_tesseract.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    src = tmp_path / "install"
    (src / "tessdata").mkdir(parents=True)
    (src / "tesseract.exe").write_bytes(b"MZ")
    (src / "tessdata" / "eng.traineddata").write_bytes(b"x")
    (src / "tessdata" / "osd.traineddata").write_bytes(b"x")
    monkey = lambda s: [src / "libtesseract-5.dll"]   # noqa: E731 (pefile can't read fakes)
    (src / "libtesseract-5.dll").write_bytes(b"MZ")
    mod.needed_dlls = monkey
    out = tmp_path / "out"
    mod.copy(src, out)
    assert (out / "tesseract.exe").is_file() and (out / "libtesseract-5.dll").is_file()
    assert (out / "tessdata" / "eng.traineddata").is_file()
    assert not (out / "tessdata" / "osd.traineddata").exists()
