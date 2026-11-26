"""Static checks of ui/ (no browser): the page only calls methods Api has, only loads
files that exist, and loads nothing from the internet."""
import re
from pathlib import Path

from loomian_bot.api import LINKS, Api

UI = Path(__file__).resolve().parents[1] / "ui"
ALLOWED_URLS = set(LINKS)


def ui_text():
    return {p: p.read_text(encoding="utf-8") for p in UI.rglob("*")
            if p.suffix in (".html", ".css", ".js")}


def test_js_calls_exist_on_api():
    js = (UI / "app.js").read_text(encoding="utf-8")
    called = set(re.findall(r"\b(?:a|p)\.([a-z_]+)\(", js))
    called |= set(re.findall(r"api\(\)\)\.([a-z_]+)\(", js))
    assert {"get_state", "start", "pause_toggle", "stop", "get_settings", "save_settings",
            "screenshot_for_setup", "set_trainer_spot", "save_template", "test_detection",
            "test_discord", "history", "reset_templates", "templates"} <= called
    missing = sorted(n for n in called if not callable(getattr(Api, n, None)))
    assert not missing, missing


def test_index_references_existing_files():
    html = (UI / "index.html").read_text(encoding="utf-8")
    refs = re.findall(r'\s(?:src|href)="([^"#][^"]*)"', html)   # not data-href
    css = (UI / "app.css").read_text(encoding="utf-8")
    refs += re.findall(r'url\("([^"]+)"\)', css)
    assert refs
    for ref in refs:
        assert not ref.startswith(("http:", "https:", "//")), ref
        assert (UI / ref).is_file(), ref


def test_no_external_urls():
    for path, text in ui_text().items():
        for url in re.findall(r"https?://[^\s\"'<>)]+", text):
            assert url in ALLOWED_URLS, f"{path.name}: {url}"


def test_ext_links_are_allowed_by_api():
    html = (UI / "index.html").read_text(encoding="utf-8")
    for url in re.findall(r'data-href="([^"]+)"', html):
        assert url in LINKS


def test_every_page_has_a_nav_button():
    html = (UI / "index.html").read_text(encoding="utf-8")
    pages = set(re.findall(r'id="page-([a-z]+)"', html))
    navs = set(re.findall(r'data-page="([a-z]+)"', html))
    assert pages == navs == {"run", "setup", "stats", "settings"}


def test_ids_used_in_js_exist_in_html():
    html = (UI / "index.html").read_text(encoding="utf-8")
    js = (UI / "app.js").read_text(encoding="utf-8")
    ids = set(re.findall(r'\$\("([a-z0-9-]+)"\)', js))
    missing = sorted(i for i in ids if f'id="{i}"' not in html)
    assert not missing, missing


def test_settings_fields_match_js():
    html = (UI / "index.html").read_text(encoding="utf-8")
    js = (UI / "app.js").read_text(encoding="utf-8")
    names = set(re.findall(r'name="([a-z_]+)"', html))
    for k in ("party_size", "target_level", "move_name", "monitor", "session_minutes",
              "break_every_min", "unknown_timeout_s", "webhook_url", "break_lo", "break_hi",
              "human", "alert_screenshot"):
        assert k in names and k in js, k
