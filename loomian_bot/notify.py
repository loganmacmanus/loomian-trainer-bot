"""Discord webhook alerts. Optional, sent from one background thread, never raises.

The webhook URL is a secret: it lives only in the data folder's settings.json and is never
logged in full.
"""
import json
import queue
import threading
import time
import urllib.error
import urllib.request
import uuid
from typing import Callable, Optional, Tuple

USERNAME = "Loomian Trainer Bot"
PREFIXES = ("https://discord.com/api/webhooks/", "https://discordapp.com/api/webhooks/",
            "https://ptb.discord.com/api/webhooks/", "https://canary.discord.com/api/webhooks/")
REPEAT_S = 60.0
TIMEOUT_S = 10
MAX_CONTENT = 1900   # Discord's limit is 2000 characters


def valid_webhook(url: Optional[str]) -> bool:
    return bool(url) and url.strip().startswith(PREFIXES)


def default_send(url: str, payload: dict, png: Optional[bytes]) -> None:
    """POST to the webhook (multipart with the screenshot when given). Raises on failure."""
    if png is None:
        body = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json"}
    else:
        boundary = uuid.uuid4().hex
        parts = [
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"payload_json\"\r\n"
            f"Content-Type: application/json\r\n\r\n".encode("utf-8"),
            json.dumps(payload).encode("utf-8"), b"\r\n",
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"files[0]\"; "
            f"filename=\"screen.png\"\r\nContent-Type: image/png\r\n\r\n".encode("utf-8"),
            png, b"\r\n", f"--{boundary}--\r\n".encode("utf-8"),
        ]
        body = b"".join(parts)
        headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
    headers["User-Agent"] = "LoomianTrainerBot (webhook, 1.0)"
    req = urllib.request.Request(url.strip(), data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            resp.read()
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise RuntimeError("Discord rate limit (HTTP 429)") from None
        raise RuntimeError(f"Discord answered HTTP {e.code}") from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"could not reach Discord ({e.reason})") from None


def payload(title: str, message: str) -> dict:
    content = f"**{title}**\n{message}" if message else f"**{title}**"
    return {"username": USERNAME, "content": content[:MAX_CONTENT],
            "allowed_mentions": {"parse": []}}


def _png(screenshot) -> Optional[bytes]:
    """Screenshot as PNG bytes: accepts bytes or a BGR ndarray; None if it can't be encoded."""
    if screenshot is None:
        return None
    if isinstance(screenshot, (bytes, bytearray)):
        return bytes(screenshot)
    try:
        import cv2
        ok, buf = cv2.imencode(".png", screenshot)
        return buf.tobytes() if ok else None
    except Exception:
        return None


class Notifier:
    def __init__(self, webhook_url: Optional[str], send: Optional[Callable] = None,
                 log: Callable[[str], None] = print, clock: Callable[[], float] = time.monotonic):
        self.webhook_url = (webhook_url or "").strip() or None
        self.send = send or default_send
        self.log = log
        self.clock = clock
        self._recent = {}
        self._queue: "queue.Queue" = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._warned = False

    @property
    def enabled(self) -> bool:
        return valid_webhook(self.webhook_url)

    def _log(self, msg: str) -> None:
        try:
            self.log(msg)
        except Exception:
            pass

    def _usable(self) -> bool:
        if not self.webhook_url:
            return False
        if not valid_webhook(self.webhook_url):
            if not self._warned:
                self._warned = True
                self._log("Discord alert skipped: webhook URL not recognised")
            return False
        return True

    def notify(self, title: str, message: str, screenshot=None) -> None:
        """Queue an alert; returns at once. Identical alerts within 60 s are sent once."""
        try:
            if not self._usable():
                return
            now = self.clock()
            key = (title, message)
            with self._lock:
                last = self._recent.get(key)
                if last is not None and now - last < REPEAT_S:
                    return
                self._recent[key] = now
                self._queue.put((payload(title, message), _png(screenshot)))
                if self._thread is None or not self._thread.is_alive():
                    self._thread = threading.Thread(target=self._worker, name="discord",
                                                    daemon=True)
                    self._thread.start()
        except Exception as e:   # never into the bot loop
            self._log(f"Discord alert failed: {e}")

    def _worker(self) -> None:
        while True:
            try:
                item = self._queue.get(timeout=30)
            except queue.Empty:
                with self._lock:
                    if self._queue.empty():
                        self._thread = None
                        return
                continue
            body, png = item
            try:
                self.send(self.webhook_url, body, png)
            except Exception as e:
                self._log(f"Discord alert failed: {e}")
            finally:
                self._queue.task_done()

    def flush(self, timeout: float = 5.0) -> None:
        """Wait (up to timeout) for queued alerts to be sent, e.g. before the app exits."""
        end = time.monotonic() + timeout
        while self._queue.unfinished_tasks and time.monotonic() < end:
            time.sleep(0.05)

    def test(self) -> Tuple[bool, str]:
        """Send a test message now (for the Settings page's Test button)."""
        if not self.webhook_url:
            return False, "No webhook URL set."
        if not valid_webhook(self.webhook_url):
            return False, "That doesn't look like a Discord webhook URL (https://discord.com/api/webhooks/...)."
        try:
            self.send(self.webhook_url, payload("Test alert", "Discord alerts are working."), None)
        except Exception as e:
            return False, f"Sending failed: {e}"
        return True, "Test message sent - check your Discord channel."
