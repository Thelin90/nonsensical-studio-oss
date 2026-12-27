"""machine.db: each topic's state, a log of every step run and each open shot's agent progress, in SQLite.

Each change is one transaction; WAL mode lets the agent and a second process (the continuity judge) share it."""

import json
import sqlite3
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from nonsensical_studio.domain.machine.states import allowed
from nonsensical_studio.domain.project.contract import checked
from nonsensical_studio.models.machine.contracts import MachineStep, MachineTopic

Row = dict[str, Any]
SCHEMA = """
CREATE TABLE IF NOT EXISTS topics (topic TEXT PRIMARY KEY, state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
    approved INTEGER NOT NULL DEFAULT 0, updated TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS steps (id INTEGER PRIMARY KEY AUTOINCREMENT, topic TEXT NOT NULL, step TEXT NOT NULL,
    start TEXT NOT NULL, "end" TEXT, result TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS shot_progress (topic TEXT NOT NULL, shot INTEGER NOT NULL, state TEXT NOT NULL,
    updated TEXT NOT NULL, PRIMARY KEY (topic, shot));
"""


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


class SqliteMachine:
    """A run is one `steps` row, opened at its start and closed once at its end; a row left open was killed."""

    def __init__(self, path: Path, now: Callable[[], str] = _now) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db, self.now = sqlite3.connect(path), now
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)

    def _rows(self, sql: str, *args: Any) -> list[Row]:
        return [dict(r) for r in self.db.execute(sql, args)]

    def add(self, topic: str) -> bool:
        with self.db:
            return self.db.execute("INSERT OR IGNORE INTO topics VALUES (?, 'idea', 0, 0, ?)", (topic, self.now()))\
                .rowcount == 1  # fmt: skip

    def topics(self) -> list[Row]:
        rows = self._rows("SELECT * FROM topics ORDER BY rowid")
        return checked([r | {"approved": bool(r["approved"])} for r in rows], MachineTopic, "machine.db topics")

    def steps(self) -> list[Row]:
        return checked(self._rows("SELECT * FROM steps ORDER BY id"), MachineStep, "machine.db steps")

    def started_today(self) -> dict[str, int]:
        """Runs per step today; a killed run is left out, so it runs again."""
        day = self.now()[:10] + "%"
        sql = 'SELECT step, count(*) FROM steps WHERE start LIKE ? AND "end" IS NOT NULL GROUP BY step'
        rows = self.db.execute(sql, (day,))
        return dict(rows.fetchall())

    def start(self, topic: str, step: str) -> int:
        with self.db:
            run = self.db.execute("INSERT INTO steps (topic, step, start) VALUES (?, ?, ?)", (topic, step, self.now()))
        return int(run.lastrowid or 0)

    def finish(self, run: int, topic: str, old: str, new: str, result: str = "", error: str = "") -> bool:
        """Close the run and move the topic from old to new together; False when the topic already left old."""
        if not allowed(old, new):
            raise ValueError(f"{topic}: {old} -> {new} is not a transition")
        now = self.now()
        with self.db:
            self.db.execute('UPDATE steps SET "end" = ?, result = ?, error = ? WHERE id = ? AND "end" IS NULL',
                            (now, result, error, run))  # fmt: skip
            return self.db.execute(
                "UPDATE topics SET state = ?, attempts = CASE WHEN ? THEN attempts + 1 ELSE 0 END, updated = ?"
                " WHERE topic = ? AND state = ?", (new, bool(error), now, topic, old)).rowcount == 1  # fmt: skip

    def _review(self, topic: str, approved: bool, new: str, result: str) -> bool:
        """The owner's answer on a topic awaiting review; False when it is not awaiting review."""
        with self.db:
            moved = self.db.execute("UPDATE topics SET approved = ?, updated = ? WHERE topic = ? AND state = "
                                    "'awaiting_review'", (approved, self.now(), topic)).rowcount == 1  # fmt: skip
        step = "approve" if approved else "reject"
        return moved and self.finish(self.start(topic, step), topic, "awaiting_review", new, result)

    def approve(self, topic: str) -> bool:
        return self._review(topic, True, "awaiting_review", "approved")

    def reject(self, topic: str, note: str) -> bool:
        """Back to produced, unapproved: the agent redoes the shot the note labels."""
        return self._review(topic, False, "produced", note)

    def progress(self, topic: str) -> dict[int, Row]:
        """Each open shot's agent state (budget spent, history, ...): a stopped run carries on from it."""
        rows = self.db.execute("SELECT shot, state FROM shot_progress WHERE topic = ?", (topic,))
        return {shot: json.loads(state) for shot, state in rows}

    def save_progress(self, topic: str, shot: int, state: Row | None) -> None:
        """Save after every step; None when the shot is done, so the next run starts it fresh."""
        with self.db:
            if state is None:
                self.db.execute("DELETE FROM shot_progress WHERE topic = ? AND shot = ?", (topic, shot))
            else:
                self.db.execute("INSERT OR REPLACE INTO shot_progress VALUES (?, ?, ?, ?)",
                                (topic, shot, json.dumps(state), self.now()))  # fmt: skip
