import os
import sys

import pytest

from loomian_bot.history import History
from loomian_bot.stats import SessionStats


def stats(start=1000.0, end=4600.0, fights=10, xp=5000, reason="target reached"):
    st = SessionStats(started_at=start, ended_at=end, fights=fights, xp_gained=xp,
                      stop_reason=reason)
    st.levels_first, st.levels_last = [30, 31], [32, 33]
    return st


def test_save_and_recent_roundtrip(tmp_path):
    h = History(tmp_path / "history.db", log=lambda m: None)
    assert h.available
    sid = h.save(stats())
    rows = h.recent()
    assert rows == [{"id": sid, "started_at": 1000.0, "ended_at": 4600.0, "fights": 10,
                     "levels_gained": 4, "xp_gained": 5000, "stop_reason": "target reached"}]
    h.save(stats(start=5000.0, end=None, fights=1, reason=None))
    assert [r["started_at"] for r in h.recent()] == [5000.0, 1000.0]   # newest first
    assert len(h.recent(limit=1)) == 1


def test_upsert_same_session(tmp_path):
    h = History(tmp_path / "history.db", log=lambda m: None)
    st = stats(end=None, fights=1, reason=None)
    sid = h.save(st)
    st.fights, st.ended_at, st.stop_reason = 7, 2000.0, "stopped by user"
    assert h.save(st, sid) == sid
    rows = h.recent()
    assert len(rows) == 1 and rows[0]["fights"] == 7 and rows[0]["stop_reason"] == "stopped by user"


def test_save_with_unknown_id_inserts(tmp_path):
    h = History(tmp_path / "history.db", log=lambda m: None)
    sid = h.save(stats(), 999)
    assert sid != 999 and len(h.recent()) == 1


def test_totals(tmp_path):
    h = History(tmp_path / "history.db", log=lambda m: None)
    assert h.totals() == {"sessions": 0, "fights": 0, "levels_gained": 0, "xp_gained": 0,
                          "hours": 0.0}
    h.save(stats())
    h.save(stats(start=10000.0, end=11800.0, fights=5, xp=100))
    assert h.totals() == {"sessions": 2, "fights": 15, "levels_gained": 8, "xp_gained": 5100,
                          "hours": 1.5}


def test_corrupt_db_is_moved_aside(tmp_path):
    p = tmp_path / "history.db"
    p.write_bytes(b"this is not a database at all" * 100)
    logs = []
    h = History(p, log=logs.append)
    assert h.available
    bad = list(tmp_path.glob("history.db.bad-*"))
    assert len(bad) == 1
    assert h.save(stats()) is not None and len(h.recent()) == 1
    assert any("moved" in m for m in logs)


@pytest.mark.skipif(sys.platform == "win32", reason="chmod can't make a folder read-only here")
def test_unwritable_dir_sets_unavailable_posix(tmp_path):
    d = tmp_path / "ro"
    d.mkdir()
    os.chmod(d, 0o500)
    try:
        h = History(d / "history.db", log=lambda m: None)
        assert h.available is False
    finally:
        os.chmod(d, 0o700)


def test_unwritable_dir_sets_unavailable(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")              # a file where the folder should be
    h = History(blocker / "sub" / "history.db", log=lambda m: None)
    assert h.available is False and h.error
    assert h.save(stats()) is None
    assert h.recent() == []
    assert h.totals()["sessions"] == 0
