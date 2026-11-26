"""Session history in SQLite (history.db in the data folder).

Never raises into the app: if the database can't be opened, `available` is False and
every method returns an empty result. A file that isn't a valid database is renamed to
history.db.bad-<timestamp> and a fresh one is started.
"""
import sqlite3
import threading
import time
from pathlib import Path
from typing import List, Optional, Union

SCHEMA = """CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY,
    started_at REAL,
    ended_at REAL,
    fights INT,
    levels_gained INT,
    xp_gained INT,
    stop_reason TEXT
)"""
COLUMNS = ("id", "started_at", "ended_at", "fights", "levels_gained", "xp_gained", "stop_reason")


class History:
    def __init__(self, path: Union[str, Path], log=print):
        self.path = Path(path)
        self.log = log
        self.available = False
        self.error: Optional[str] = None
        self._lock = threading.Lock()
        try:
            self._open()
        except Exception as first:
            if self._move_aside(first):
                try:
                    self._open()
                except Exception as e:
                    self._fail(e)
            else:
                self._fail(first)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.path), timeout=5, check_same_thread=False)

    def _open(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        con = self._connect()
        try:   # closed even on error, so Windows lets a bad file be renamed
            with con:
                con.execute(SCHEMA)
                con.execute("SELECT COUNT(*) FROM sessions").fetchone()
        finally:
            con.close()
        self.available = True

    def _move_aside(self, err: Exception) -> bool:
        """A file that isn't a database: rename it so a fresh one can be made."""
        if not isinstance(err, sqlite3.DatabaseError) or not self.path.is_file():
            return False
        if "locked" in str(err).lower():
            return False
        bad = self.path.with_name(f"{self.path.name}.bad-{time.strftime('%Y%m%d-%H%M%S')}")
        try:
            self.path.rename(bad)
        except OSError:
            return False
        self.log(f"history.db was unreadable ({err}); moved it to {bad.name}")
        return True

    def _fail(self, err: Exception) -> None:
        self.available = False
        self.error = str(err)
        self.log(f"history unavailable: {err}")

    def save(self, stats, session_id: Optional[int] = None) -> Optional[int]:
        """Insert (session_id None) or update a session row; returns its id (None on failure)."""
        if not self.available:
            return session_id
        row = (stats.started_at, stats.ended_at, int(stats.fights), int(stats.levels_gained()),
               int(stats.xp_gained), stats.stop_reason)
        try:
            with self._lock:
                con = self._connect()
                try:
                    with con:
                        if session_id is not None:
                            cur = con.execute(
                                "UPDATE sessions SET started_at=?, ended_at=?, fights=?, "
                                "levels_gained=?, xp_gained=?, stop_reason=? WHERE id=?",
                                row + (session_id,))
                            if cur.rowcount:
                                return session_id
                        cur = con.execute(
                            "INSERT INTO sessions (started_at, ended_at, fights, levels_gained, "
                            "xp_gained, stop_reason) VALUES (?, ?, ?, ?, ?, ?)", row)
                        return int(cur.lastrowid)
                finally:
                    con.close()
        except Exception as e:
            self.log(f"could not save the session to history: {e}")
            return session_id

    def recent(self, limit: int = 50) -> List[dict]:
        """Newest sessions first."""
        if not self.available:
            return []
        try:
            with self._lock:
                con = self._connect()
                try:
                    rows = con.execute(
                        f"SELECT {', '.join(COLUMNS)} FROM sessions "
                        "ORDER BY started_at DESC, id DESC LIMIT ?", (int(limit),)).fetchall()
                finally:
                    con.close()
        except Exception as e:
            self.log(f"could not read history: {e}")
            return []
        return [dict(zip(COLUMNS, r)) for r in rows]

    def totals(self) -> dict:
        empty = {"sessions": 0, "fights": 0, "levels_gained": 0, "xp_gained": 0, "hours": 0.0}
        if not self.available:
            return empty
        try:
            with self._lock:
                con = self._connect()
                try:
                    r = con.execute(
                        "SELECT COUNT(*), COALESCE(SUM(fights), 0), COALESCE(SUM(levels_gained), 0),"
                        " COALESCE(SUM(xp_gained), 0),"
                        " COALESCE(SUM(MAX(0, COALESCE(ended_at, started_at) - started_at)), 0)"
                        " FROM sessions").fetchone()
                finally:
                    con.close()
        except Exception as e:
            self.log(f"could not read history: {e}")
            return empty
        return {"sessions": int(r[0]), "fights": int(r[1]), "levels_gained": int(r[2]),
                "xp_gained": int(r[3]), "hours": round(float(r[4]) / 3600.0, 2)}
