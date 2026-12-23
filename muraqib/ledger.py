"""Append-only, integrity-verifiable audit ledger (SHA-256 hash chain on SQLite).

Tamper-EVIDENT, not immutable: anyone with DB write access can rewrite rows, but
verify_chain() will report the first broken sequence number. Signed checkpoints
or an external anchor are a later upgrade.
"""
from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone

from .models import canonical_json, sha256_hex

GENESIS = "0" * 64


def _entry_hash(seq: int, ts: str, kind: str, payload_json: str, prev_hash: str) -> str:
    return sha256_hex(canonical_json([seq, ts, kind, payload_json, prev_hash]))


class Ledger:
    def __init__(self, path: str = ":memory:", clock=None):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.RLock()
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS entries ("
            " seq INTEGER PRIMARY KEY, ts TEXT NOT NULL, kind TEXT NOT NULL,"
            " payload TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL)"
        )
        self._db.commit()

    # The only write API. There is deliberately no update/delete method.
    def append(self, kind: str, payload: dict) -> int:
        with self._lock:
            cur = self._db.execute("SELECT seq, hash FROM entries ORDER BY seq DESC LIMIT 1")
            row = cur.fetchone()
            seq, prev = (row[0] + 1, row[1]) if row else (1, GENESIS)
            ts = self._clock().isoformat()
            pj = canonical_json(payload)
            h = _entry_hash(seq, ts, kind, pj, prev)
            self._db.execute(
                "INSERT INTO entries (seq, ts, kind, payload, prev_hash, hash) VALUES (?,?,?,?,?,?)",
                (seq, ts, kind, pj, prev, h),
            )
            self._db.commit()
            return seq

    def entries(self) -> list[dict]:
        with self._lock:
            cur = self._db.execute("SELECT seq, ts, kind, payload, prev_hash, hash FROM entries ORDER BY seq")
            return [dict(zip(("seq", "ts", "kind", "payload", "prev_hash", "hash"), r)) for r in cur]

    def verify_chain(self) -> int | None:
        """Return None if intact, else the first broken sequence number."""
        prev = GENESIS
        expected_seq = 1
        for e in self.entries():
            if e["seq"] != expected_seq or e["prev_hash"] != prev:
                return e["seq"]
            if _entry_hash(e["seq"], e["ts"], e["kind"], e["payload"], e["prev_hash"]) != e["hash"]:
                return e["seq"]
            prev = e["hash"]
            expected_seq += 1
        return None

    # Test-only helper to simulate an attacker with raw DB access.
    def _tamper(self, seq: int, payload: str) -> None:
        with self._lock:
            self._db.execute("UPDATE entries SET payload=? WHERE seq=?", (payload, seq))
            self._db.commit()
