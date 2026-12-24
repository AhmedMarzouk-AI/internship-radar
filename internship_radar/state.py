"""SQLite state: what we have already shown, so a daily run is a daily delta."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from .models import Posting

SCHEMA = """
CREATE TABLE IF NOT EXISTS seen (
    canonical_key TEXT PRIMARY KEY,
    title         TEXT NOT NULL,
    company       TEXT NOT NULL,
    url           TEXT NOT NULL,
    sources       TEXT NOT NULL,
    score         REAL NOT NULL,
    first_seen    TEXT NOT NULL,
    last_seen     TEXT NOT NULL
);
"""


class State:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def is_new(self, posting: Posting) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM seen WHERE canonical_key = ?", (posting.canonical_key,)
        ).fetchone()
        return row is None

    def mark(self, postings: list[Posting], now: str) -> int:
        new = 0
        for posting in postings:
            existed = not self.is_new(posting)
            self.conn.execute(
                """INSERT INTO seen (canonical_key, title, company, url, sources, score,
                                     first_seen, last_seen)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(canonical_key) DO UPDATE SET
                     last_seen = excluded.last_seen,
                     score = excluded.score,
                     sources = excluded.sources""",
                (posting.canonical_key, posting.title, posting.company, posting.url,
                 ",".join([posting.source] + posting.also_on), posting.score,
                 now, now),
            )
            if not existed:
                new += 1
        self.conn.commit()
        return new

    def count(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) FROM seen").fetchone()[0])

    def close(self) -> None:
        self.conn.close()
