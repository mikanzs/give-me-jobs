"""Live refresh: a cheap way for the open page to tell whether the board may read differently since it last looked,
so the board is computed again only then, not on every poll.

The board's version changes when anything in the tracker changed (a Run, the CLI or the board itself wrote to it).
Telling costs one question to SQLite, which counts the commits other connections made since this one last asked
(PRAGMA data_version); the watching connection only ever asks that. Polls in between read nothing else."""
from __future__ import annotations

import secrets
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from ..db import Tracker


class Changes:
    """The version of one workspace's board, for as long as the board runs."""

    def __init__(self, tracker_path: Path):
        self.path = tracker_path
        self.launch = secrets.token_hex(4)  # a page left open across a restart never mistakes one board for another
        self.lock = threading.Lock()  # the board answers each request on its own thread
        self.conn: sqlite3.Connection | None = None
        self.seen: int | None = None  # SQLite's count of commits, when last asked
        self.changes = 0

    def version(self, now: datetime) -> str:
        """The board's version at `now`: the same until something changes, or the next minute begins (the times on
        the cards and in the header read from the clock)."""
        with self.lock:
            if self.conn is None:
                Tracker(self.path).conn.close()  # the tracker exists, with its tables, before it is watched
                self.conn = sqlite3.connect(str(self.path), check_same_thread=False)
            seen = self.conn.execute("PRAGMA data_version").fetchall()[0][0]  # read to the end: no read stays open
            if seen != self.seen:
                self.seen, self.changes = seen, self.changes + 1
            return f"{self.launch}.{self.changes}.{now:%Y%m%d%H%M}"

    def close(self) -> None:
        with self.lock:
            if self.conn is not None:
                self.conn.close()
                self.conn = None
