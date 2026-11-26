import threading

import numpy as np

from loomian_bot import notify
from loomian_bot.notify import Notifier

URL = "https://discord.com/api/webhooks/123/abc"


class Sender:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail
        self.event = threading.Event()

    def __call__(self, url, payload, png):
        self.calls.append((url, payload, png))
        self.event.set()
        if self.fail:
            raise RuntimeError("Discord rate limit (HTTP 429)")


def test_send_failure_never_raises():
    send, logs = Sender(fail=True), []
    n = Notifier(URL, send=send, log=logs.append)
    n.notify("Bot stopped", "reason one")
    n.flush()
    assert any("Discord alert failed" in m for m in logs)
    send.fail = False
    n.notify("Bot stopped", "reason two")      # the worker survived the failure
    n.flush()
    assert len(send.calls) == 2


def test_rejects_non_discord_url():
    send, logs = Sender(), []
    n = Notifier("https://example.com/hook", send=send, log=logs.append)
    n.notify("t", "m")
    n.notify("t2", "m2")
    n.flush()
    assert send.calls == []
    assert logs.count("Discord alert skipped: webhook URL not recognised") == 1
    ok, msg = n.test()
    assert not ok and "webhook" in msg.lower()


def test_duplicate_suppressed():
    send = Sender()
    t = {"now": 0.0}
    n = Notifier(URL, send=send, log=lambda m: None, clock=lambda: t["now"])
    n.notify("Bot stopped", "same")
    n.notify("Bot stopped", "same")
    t["now"] = 30
    n.notify("Bot stopped", "same")
    n.notify("Bot stopped", "different")
    t["now"] = 61
    n.notify("Bot stopped", "same")
    n.flush()
    assert [c[1]["content"] for c in send.calls] == [
        "**Bot stopped**\nsame", "**Bot stopped**\ndifferent", "**Bot stopped**\nsame"]


def test_empty_url_noop():
    for url in ("", None, "   "):
        send, logs = Sender(), []
        n = Notifier(url, send=send, log=logs.append)
        n.notify("t", "m")
        n.flush()
        assert send.calls == [] and logs == [] and not n.enabled
        assert n.test() == (False, "No webhook URL set.")


def test_payload_shape():
    send = Sender()
    n = Notifier(URL, send=send, log=lambda m: None)
    n.notify("Target reached", "All 7 Loomians are level 55.")
    n.flush()
    url, payload, png = send.calls[0]
    assert url == URL and png is None
    assert payload["username"] == "Loomian Trainer Bot"
    assert "Target reached" in payload["content"]
    assert "All 7 Loomians are level 55." in payload["content"]
    assert payload["allowed_mentions"] == {"parse": []}


def test_screenshot_is_png_bytes():
    send = Sender()
    n = Notifier(URL, send=send, log=lambda m: None)
    n.notify("Watchdog", "frozen", screenshot=np.zeros((20, 30, 3), np.uint8))
    n.flush()
    png = send.calls[0][2]
    assert png[:8] == b"\x89PNG\r\n\x1a\n"


def test_test_button_sync():
    send = Sender()
    ok, msg = Notifier(URL, send=send, log=lambda m: None).test()
    assert ok and len(send.calls) == 1
    ok, msg = Notifier(URL, send=Sender(fail=True), log=lambda m: None).test()
    assert not ok and "429" in msg


def test_long_message_truncated():
    p = notify.payload("t", "x" * 5000)
    assert len(p["content"]) <= notify.MAX_CONTENT


def test_default_send_builds_multipart(monkeypatch):
    seen = {}

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b""

    def fake_urlopen(req, timeout):
        seen["req"] = req
        return Resp()
    monkeypatch.setattr(notify.urllib.request, "urlopen", fake_urlopen)
    notify.default_send(URL, {"content": "hi"}, b"PNGDATA")
    req = seen["req"]
    assert req.get_header("Content-type").startswith("multipart/form-data; boundary=")
    assert b"payload_json" in req.data and b"PNGDATA" in req.data
    notify.default_send(URL, {"content": "hi"}, None)
    assert seen["req"].get_header("Content-type") == "application/json"


def test_default_send_http_error_message(monkeypatch):
    import urllib.error

    def fake_urlopen(req, timeout):
        raise urllib.error.HTTPError(URL, 429, "Too Many Requests", {}, None)
    monkeypatch.setattr(notify.urllib.request, "urlopen", fake_urlopen)
    try:
        notify.default_send(URL, {"content": "hi"}, None)
    except RuntimeError as e:
        assert "429" in str(e) and "abc" not in str(e)   # the secret URL is never in the message
    else:
        raise AssertionError("expected RuntimeError")
