"""Appointments and an append-only action log in SQLite."""

from __future__ import annotations

import sqlite3
import threading


class SlotTaken(Exception):
    pass


class Store:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS appointments(
              id INTEGER PRIMARY KEY, phone TEXT NOT NULL, doctor TEXT NOT NULL,
              starts TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);
            CREATE UNIQUE INDEX IF NOT EXISTS one_per_slot
              ON appointments(doctor, starts) WHERE active;
            CREATE TABLE IF NOT EXISTS actions(
              confirmation TEXT PRIMARY KEY, kind TEXT NOT NULL, phone TEXT NOT NULL,
              doctor TEXT NOT NULL, starts TEXT NOT NULL,
              at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            """
        )

    def find(self, phone: str, doctor: str | None = None) -> list[dict]:
        query = "SELECT id, phone, doctor, starts FROM appointments WHERE active AND phone=?"
        rows = self.db.execute(query + " ORDER BY starts", (phone,)).fetchall()
        found = [dict(zip(("id", "phone", "doctor", "starts"), row, strict=True)) for row in rows]
        return [row for row in found if doctor in (None, row["doctor"])]

    def apply(self, confirmation: str, kind: str, phone: str, doctor: str, starts: str, old=None):
        """Run one confirmed action exactly once, however often it is submitted."""
        with self.lock, self.db:
            if self.db.execute(
                "SELECT 1 FROM actions WHERE confirmation=?", (confirmation,)
            ).fetchone():
                return
            if old is not None:
                self.db.execute("UPDATE appointments SET active=0 WHERE id=?", (old,))
            if kind in ("book", "reschedule"):
                try:
                    self.db.execute(
                        "INSERT INTO appointments(phone, doctor, starts) VALUES(?,?,?)",
                        (phone, doctor, starts),
                    )
                except sqlite3.IntegrityError:
                    raise SlotTaken from None
            self.db.execute(
                "INSERT INTO actions(confirmation, kind, phone, doctor, starts) VALUES(?,?,?,?,?)",
                (confirmation, kind, phone, doctor, starts),
            )

    def actions(self) -> list[dict]:
        rows = self.db.execute("SELECT kind, phone, doctor, starts, at FROM actions ORDER BY rowid")
        return [
            dict(zip(("kind", "phone", "doctor", "starts", "at"), r, strict=True)) for r in rows
        ]
