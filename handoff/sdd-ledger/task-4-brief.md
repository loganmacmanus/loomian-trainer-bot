### Task 4: Discord alerts
**Files:** Create `loomian_bot/notify.py`, `tests/test_notify.py`.
**Interfaces — Produces:**
- `Notifier(webhook_url: str|None, send=None, log=print)`. `send(url, payload: dict, png: bytes|None)` is injectable; the default uses urllib with a multipart upload when `png` is set.
- `notify(title: str, message: str, screenshot=None) -> None` queues the message to one background thread.
- `test() -> tuple[bool, str]` sends synchronously for the Settings Test button.
- Empty or None URL is a no-op.
- Only `https://discord.com/api/webhooks/` and `https://discordapp.com/api/webhooks/` URLs are accepted. Anything else logs "webhook URL not recognised".
- Repeat suppression: identical title+message within 60 s is sent once.
- [ ] Tests:
  - `test_send_failure_never_raises`: the fake send raises; `notify` returns, a log line is written, and the thread survives.
  - `test_rejects_non_discord_url`.
  - `test_duplicate_suppressed`.
  - `test_empty_url_noop`.
  - `test_payload_shape`: payload has `content` containing title and message, and username `"Loomian Trainer Bot"`.
- [ ] RED, implement, GREEN, commit.

