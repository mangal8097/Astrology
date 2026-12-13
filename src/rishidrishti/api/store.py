"""Persistence with consent, encryption at rest, retention and audit logging (SQLite via stdlib).

Privacy design:
  * Birth details and event descriptions are Fernet-encrypted; the key comes from the environment
    (RISHIDRISHTI_DATA_KEY) or is passed in - never stored beside the database.
  * No profile is created without an explicit consent record (version + timestamp).
  * Every access/creation/deletion is written to `audit_log` (actor + action, no plaintext data).
  * `purge_expired` hard-deletes profiles past retention; `delete_profile` implements erasure and
    cascades to events. The append-only prediction log holds NO personal data by design - forecast
    payloads reference a pseudonymous profile id only (verified by a test).
HONEST LIMITS: encryption at rest does not protect a running process's memory or the key itself; there
is no user authentication in this module (API key only, see api/app.py); SQLite file permissions are
the OS's job. See docs/SECURITY_AND_PRIVACY.md.
"""
from __future__ import annotations

import functools
import json
import sqlite3
import threading
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"  # package data: also found when installed
CONSENT_VERSION = "2026-12-v1"


class ConsentRequired(PermissionError):
    pass


class NotFound(KeyError):
    pass


def generate_key() -> str:
    return Fernet.generate_key().decode()


def _locked(fn):
    """Serialise access to the shared SQLite connection (re-entrant: methods call each other)."""

    @functools.wraps(fn)
    def wrapper(self, *a, **kw):
        with self._lock:
            return fn(self, *a, **kw)

    return wrapper


class Store:
    def __init__(self, db_path: str | Path = ":memory:", key: str | None = None,
                 clock=None) -> None:
        if key is None:
            raise ValueError("an encryption key is required (RISHIDRISHTI_DATA_KEY); none is generated "
                             "implicitly, so data cannot silently become unreadable")
        self._fernet = Fernet(key.encode() if isinstance(key, str) else key)
        self._clock = clock or (lambda: datetime.now(UTC))
        # FastAPI runs sync endpoints on a thread pool. check_same_thread=False allows that, and
        # every public method takes self._lock so the single connection is never used concurrently.
        self.db = sqlite3.connect(str(db_path), check_same_thread=False)
        self._lock = threading.RLock()
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.migrate()

    # ------------------------------------------------------------ migrations
    @_locked
    def migrate(self) -> list[str]:
        applied: list[str] = []
        have = set()
        try:
            have = {r["version"] for r in self.db.execute("SELECT version FROM schema_migrations")}
        except sqlite3.OperationalError:
            pass
        for path in sorted(MIGRATIONS_DIR.glob("*.sqlite.sql")):
            version = path.name.split(".")[0]
            if version in have:
                continue
            self.db.executescript(path.read_text(encoding="utf-8"))
            self.db.execute("INSERT INTO schema_migrations(version, applied_at) VALUES (?,?)",
                            (version, self._now()))
            self.db.commit()
            applied.append(version)
        return applied

    def _now(self) -> str:
        return self._clock().astimezone(UTC).isoformat()

    def _audit(self, actor: str, action: str, profile_id: str | None = None, detail: str = "") -> None:
        self.db.execute("INSERT INTO audit_log(at, actor, action, profile_id, detail) VALUES (?,?,?,?,?)",
                        (self._now(), actor, action, profile_id, detail))

    def _enc(self, obj) -> bytes:
        return self._fernet.encrypt(json.dumps(obj, sort_keys=True).encode())

    def _dec(self, blob: bytes):
        try:
            return json.loads(self._fernet.decrypt(blob))
        except InvalidToken as e:
            raise ValueError("cannot decrypt: wrong key or corrupted data") from e

    # ------------------------------------------------------------ profiles
    @_locked
    def create_profile(self, label: str, birth: dict, *, consent: bool, actor: str,
                       retention_days: int = 365) -> str:
        if not consent:
            raise ConsentRequired("explicit consent is required to store birth details")
        if retention_days < 1:
            raise ValueError("retention_days must be >= 1")
        pid = str(uuid.uuid4())
        now = self._clock().astimezone(UTC)
        self.db.execute(
            "INSERT INTO profiles(id,label,birth_ciphertext,consent_version,consent_at,retention_until,created_at)"
            " VALUES (?,?,?,?,?,?,?)",
            (pid, label, self._enc(birth), CONSENT_VERSION, now.isoformat(),
             (now.date() + timedelta(days=retention_days)).isoformat(), now.isoformat()))
        self._audit(actor, "create_profile", pid)
        self.db.commit()
        return pid

    @_locked
    def get_birth(self, profile_id: str, actor: str) -> dict:
        row = self.db.execute("SELECT birth_ciphertext FROM profiles WHERE id=?", (profile_id,)).fetchone()
        if row is None:
            raise NotFound(profile_id)
        self._audit(actor, "read_birth", profile_id)
        self.db.commit()
        return self._dec(row["birth_ciphertext"])

    @_locked
    def delete_profile(self, profile_id: str, actor: str) -> None:
        cur = self.db.execute("DELETE FROM profiles WHERE id=?", (profile_id,))
        if cur.rowcount == 0:
            raise NotFound(profile_id)
        self._audit(actor, "delete_profile", profile_id)
        self.db.commit()

    @_locked
    def purge_expired(self, actor: str = "system") -> int:
        today = self._clock().astimezone(UTC).date().isoformat()
        ids = [r["id"] for r in self.db.execute("SELECT id FROM profiles WHERE retention_until < ?", (today,))]
        for pid in ids:
            self.db.execute("DELETE FROM profiles WHERE id=?", (pid,))
            self._audit(actor, "purge_expired", pid)
        self.db.commit()
        return len(ids)

    # ------------------------------------------------------------ events
    @_locked
    def add_event(self, profile_id: str, category: str, start: date, description: str, *,
                  end: date | None = None, certainty: str = "exact", actor: str) -> str:
        if self.db.execute("SELECT 1 FROM profiles WHERE id=?", (profile_id,)).fetchone() is None:
            raise NotFound(profile_id)
        eid = str(uuid.uuid4())
        self.db.execute(
            "INSERT INTO events(id,profile_id,category,start_date,end_date,date_certainty,detail_ciphertext,created_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (eid, profile_id, category, start.isoformat(), end.isoformat() if end else None, certainty,
             self._enc({"description": description}), self._now()))
        self._audit(actor, "add_event", profile_id)
        self.db.commit()
        return eid

    @_locked
    def list_events(self, profile_id: str, actor: str) -> list[dict]:
        rows = self.db.execute("SELECT * FROM events WHERE profile_id=? ORDER BY start_date", (profile_id,)).fetchall()
        self._audit(actor, "list_events", profile_id)
        self.db.commit()
        return [{"id": r["id"], "category": r["category"], "start": r["start_date"], "end": r["end_date"],
                 "date_certainty": r["date_certainty"],
                 "description": self._dec(r["detail_ciphertext"])["description"]} for r in rows]

    @_locked
    def audit_entries(self) -> list[dict]:
        return [dict(r) for r in self.db.execute("SELECT * FROM audit_log ORDER BY id")]

    # ------------------------------------------------------------ DB-level append-only prediction log
    @_locked
    def log_append(self, entry: dict) -> None:
        self.db.execute(
            "INSERT INTO prediction_log(seq,kind,written_at,payload,prev_hash,hash) VALUES (?,?,?,?,?,?)",
            (entry["seq"], entry["kind"], entry["written_at"], json.dumps(entry["payload"], sort_keys=True),
             entry["prev_hash"], entry["hash"]))
        self.db.commit()

    @_locked
    def log_entries(self) -> list[dict]:
        return [{**dict(r), "payload": json.loads(r["payload"])}
                for r in self.db.execute("SELECT * FROM prediction_log ORDER BY seq")]
