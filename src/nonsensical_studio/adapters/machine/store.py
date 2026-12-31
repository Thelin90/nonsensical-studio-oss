"""machine.db: each topic's state, every step run, each open shot's progress, an outbox of events and findings.

Each change is one transaction; WAL mode lets the agent and a second process (the continuity judge) share it."""

import json
import sqlite3
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from nonsensical_studio.domain.machine.states import allowed
from nonsensical_studio.domain.project.contract import checked
from nonsensical_studio.models.machine.contracts import MachineStep, MachineTopic, TrajectoryStep

Row = dict[str, Any]
SCHEMA = """
CREATE TABLE IF NOT EXISTS topics (topic TEXT PRIMARY KEY, state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
    approved INTEGER NOT NULL DEFAULT 0, updated TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS steps (id INTEGER PRIMARY KEY AUTOINCREMENT, topic TEXT NOT NULL, step TEXT NOT NULL,
    start TEXT NOT NULL, "end" TEXT, result TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS shot_progress (topic TEXT NOT NULL, shot INTEGER NOT NULL, state TEXT NOT NULL,
    updated TEXT NOT NULL, PRIMARY KEY (topic, shot));
CREATE TABLE IF NOT EXISTS outbox (id INTEGER PRIMARY KEY AUTOINCREMENT, topic TEXT NOT NULL, kind TEXT NOT NULL,
    payload TEXT NOT NULL, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS consumers (name TEXT PRIMARY KEY, hwm INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS findings (id INTEGER PRIMARY KEY AUTOINCREMENT, topic TEXT NOT NULL, shot INTEGER NOT NULL,
    kind TEXT NOT NULL, reason TEXT NOT NULL, "by" TEXT NOT NULL, created TEXT NOT NULL, resolved TEXT);
CREATE TABLE IF NOT EXISTS agent_runs (run_id TEXT PRIMARY KEY, topic TEXT NOT NULL, engine TEXT NOT NULL,
    models TEXT NOT NULL, started TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS trajectory_steps (run_id TEXT NOT NULL, topic TEXT NOT NULL, shot INTEGER NOT NULL,
    n INTEGER NOT NULL, tool TEXT NOT NULL, instruction TEXT NOT NULL, why TEXT NOT NULL, result TEXT NOT NULL,
    still_sha TEXT NOT NULL, trace_ids TEXT NOT NULL, ts TEXT NOT NULL, PRIMARY KEY (run_id, shot, n));
CREATE TABLE IF NOT EXISTS bandit (topic TEXT NOT NULL, decision TEXT NOT NULL, bucket TEXT NOT NULL, arm TEXT NOT NULL,
    wins REAL NOT NULL, losses REAL NOT NULL, PRIMARY KEY (topic, decision, bucket, arm));
"""
# what a learner needs per step (domain/agent/rl.py), added to older databases as nullable columns
RL = {
    "state": "TEXT",
    "action": "TEXT",
    "decisions": "TEXT",
    "propensity": "REAL",
    "gpu_minutes": "REAL",
    "reward": "REAL",
    "reward_version": "TEXT",
    "terminal_reward": "REAL",
}
JSON = ("trace_ids", "models", "state", "decisions")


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
        have = {r[1] for r in self.db.execute("PRAGMA table_info(trajectory_steps)")}
        for column in RL.keys() - have:
            self.db.execute(f"ALTER TABLE trajectory_steps ADD COLUMN {column} {RL[column]}")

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

    def open_run(self, topic: str, engine: str, models: Row) -> str:
        """One agent run: its steps carry this id, with the engine and model versions that made them."""
        run_id = uuid.uuid4().hex[:12]
        with self.db:
            self.db.execute("INSERT INTO agent_runs VALUES (?, ?, ?, ?, ?)",
                            (run_id, topic, engine, json.dumps(models), self.now()))  # fmt: skip
        return run_id

    def record_step(self, run_id: str, topic: str, shot: int, step: Row, state: Row, event: str = "") -> None:
        """The runner's record of one step, its shot's progress and its outbox event, in one transaction: a run
        killed between steps resumes with every step written once."""
        with self.db:
            n = self.db.execute("SELECT count(*) FROM trajectory_steps WHERE run_id = ? AND shot = ?",
                                (run_id, shot)).fetchone()[0] + 1  # fmt: skip
            row = {
                "run_id": run_id,
                "topic": topic,
                "shot": shot,
                "n": n,
                "instruction": step.get("instruction", ""),
                "why": step.get("why", ""),
                "ts": self.now(),
            } | {k: step[k] for k in ("tool", "result", "still_sha")}
            row |= {k: json.dumps(v) if k in JSON else v for k in ("trace_ids", *RL) if (v := step.get(k)) is not None}
            self.db.execute(f"INSERT INTO trajectory_steps ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                            tuple(row.values()))  # fmt: skip
            self.db.execute("INSERT OR REPLACE INTO shot_progress VALUES (?, ?, ?, ?)",
                            (topic, shot, json.dumps(state), self.now()))  # fmt: skip
            if event:
                self.db.execute(
                    "INSERT INTO outbox (topic, kind, payload, created) VALUES (?, ?, ?, ?)",
                    (topic, event, json.dumps({"shot": shot, "result": step["result"]}), self.now()),
                )

    def trajectory(self, topic: str, shot: int | None = None) -> list[Row]:
        """Every recorded step, oldest run first, with its run's engine and models: an attempt to replay."""
        rows = self._rows("SELECT s.*, r.engine, r.models FROM trajectory_steps s JOIN agent_runs r USING (run_id)"
                          " WHERE s.topic = ? AND coalesce(?, s.shot) = s.shot ORDER BY r.started, s.shot, s.n",
                          topic, shot)  # fmt: skip
        rows = [r | {k: json.loads(r[k]) for k in JSON if r[k] is not None} for r in rows]
        return checked(rows, TrajectoryStep, "machine.db trajectory_steps")

    def set_terminal(self, rewards: dict[tuple[str, int, int], float]) -> None:
        """The owner's verdict on each attempt's last step, keyed by (run, shot, step)."""
        with self.db:
            self.db.executemany("UPDATE trajectory_steps SET terminal_reward = ? WHERE run_id = ? AND shot = ? AND"
                                " n = ?", [(r, *key) for key, r in rewards.items()])  # fmt: skip

    def evidence(self, topic: str) -> dict[tuple[str, str, str], tuple[float, float]]:
        """The strategy bandit's evidence for a topic (domain/agent/bandit.py)."""
        rows = self.db.execute("SELECT decision, bucket, arm, wins, losses FROM bandit WHERE topic = ?", (topic,))
        return {(d, b, a): (w, lo) for d, b, a, w, lo in rows}

    def save_evidence(self, topic: str, ev: dict[tuple[str, str, str], tuple[float, float]]) -> None:
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO bandit VALUES (?, ?, ?, ?, ?, ?)",
                                [(topic, *key, w, lo) for key, (w, lo) in ev.items()])  # fmt: skip

    def emit(self, topic: str, kind: str, payload: Row) -> int:
        """Append an event to the outbox (append-only); consumers read past their high-water mark."""
        with self.db:
            row = self.db.execute("INSERT INTO outbox (topic, kind, payload, created) VALUES (?, ?, ?, ?)",
                                  (topic, kind, json.dumps(payload), self.now()))  # fmt: skip
        return int(row.lastrowid or 0)

    def events(self, consumer: str, topic: str | None = None) -> list[Row]:
        """Events after the consumer's mark, oldest first."""
        rows = self._rows("SELECT * FROM outbox WHERE id > ? AND coalesce(?, topic) = topic ORDER BY id",
                          self.mark(consumer), topic)  # fmt: skip
        return [r | {"payload": json.loads(r["payload"])} for r in rows]

    def mark(self, consumer: str, topic: str | None = None) -> int:
        """The consumer's high-water mark; with a topic, how many of its events are still unread."""
        hwm = (self.db.execute("SELECT hwm FROM consumers WHERE name = ?", (consumer,)).fetchone() or [0])[0]
        if topic is None:
            return int(hwm)
        sql = "SELECT count(*) FROM outbox WHERE id > ? AND topic = ?"
        return int(self.db.execute(sql, (hwm, topic)).fetchone()[0])

    def consume(self, consumer: str, event: int, findings: list[Row]) -> None:
        """Write an event's findings and move the mark past it in one transaction: a killed consumer repeats nothing."""
        with self.db:
            self.db.executemany(
                'INSERT INTO findings (topic, shot, kind, reason, "by", created) VALUES (?, ?, ?, ?, ?, ?)',
                [(f["topic"], f["shot"], f["kind"], f["reason"], consumer, self.now()) for f in findings],
            )
            self.db.execute("INSERT OR REPLACE INTO consumers VALUES (?, max(?, coalesce((SELECT hwm FROM consumers"
                            " WHERE name = ?), 0)))", (consumer, event, consumer))  # fmt: skip

    def findings(self, topic: str) -> list[Row]:
        """Open findings, oldest first."""
        return self._rows("SELECT * FROM findings WHERE topic = ? AND resolved IS NULL ORDER BY id", topic)

    def resolve(self, topic: str, shot: int) -> None:
        """A shot redone: its findings are closed, and the next event on it is judged afresh."""
        with self.db:
            self.db.execute("UPDATE findings SET resolved = ? WHERE topic = ? AND shot = ? AND resolved IS NULL",
                            (self.now(), topic, shot))  # fmt: skip
