"""Life-event records and the append-only record log shared by analysis and forecasting.

Integrity design (spec 2.E, 4):
  * `RecordKind.RETROSPECTIVE` (written after the outcome is known) and `RecordKind.FORECAST`
    (written before) are distinct and never convertible. A forecast carries `made_at` and an
    `evaluation_opens` date strictly later than `made_at`.
  * The log is append-only and hash-chained (each entry stores the SHA-256 of the previous
    entry), so silent edits or deletions are detectable by `verify()`.
  * HONEST LIMIT: a local hash chain proves internal consistency, not wall-clock honesty - the
    machine owner could rebuild the whole chain. For real preregistration, publish the head hash
    externally (e.g. commit it somewhere timestamped, or send it to a third party).
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, date, datetime
from enum import Enum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, model_validator

FORBIDDEN_CLAIM_TERMS = re.compile(
    r"\b(death|die|dies|dying|fatal|cancer|terminal|serious illness|heart attack|stroke|accident|"
    r"crash|divorce|separation|pregnan\w*|miscarriage|bankrupt\w*|financial ruin|ruin)\b", re.IGNORECASE)

EVENT_CATEGORIES = (
    "education", "employment_change", "promotion", "business_launch", "business_closure",
    "marriage_or_relationship", "relocation", "travel", "property", "financial_gain",
    "financial_loss", "achievement", "setback", "other",
)


class RecordKind(str, Enum):
    RETROSPECTIVE = "retrospective_interpretation"
    FORECAST = "prospective_forecast"


class LifeEvent(BaseModel):
    model_config = ConfigDict(frozen=True)
    id: str
    category: str
    description: str
    start: date
    end: date | None = None  # date range if the date is approximate
    date_certainty: str = "exact"  # exact | month | approximate
    source_of_date: str = "self-reported"

    @model_validator(mode="after")
    def _valid(self):
        if self.category not in EVENT_CATEGORIES:
            raise ValueError(f"unknown category '{self.category}'; use one of {EVENT_CATEGORIES}")
        if self.end is not None and self.end < self.start:
            raise ValueError("event end precedes start")
        return self


class LogEntry(BaseModel):
    model_config = ConfigDict(frozen=True)
    seq: int
    kind: RecordKind
    written_at: str  # ISO UTC, set by the log, never by the caller
    payload: dict
    prev_hash: str
    hash: str


def _digest(seq: int, kind: str, written_at: str, payload: dict, prev_hash: str) -> str:
    blob = json.dumps({"seq": seq, "kind": kind, "written_at": written_at, "payload": payload,
                       "prev": prev_hash}, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(blob.encode()).hexdigest()


GENESIS = "0" * 64


class RecordLog:
    """Append-only JSONL file with a hash chain."""

    def __init__(self, path: Path | str | None = None, clock=None) -> None:
        self.path = Path(path) if path else None
        self._clock = clock or (lambda: datetime.now(UTC))
        self.entries: list[LogEntry] = []
        if self.path and self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    self.entries.append(LogEntry.model_validate_json(line))
            self.verify()

    @property
    def head(self) -> str:
        return self.entries[-1].hash if self.entries else GENESIS

    def append(self, kind: RecordKind, payload: dict) -> LogEntry:
        seq = len(self.entries)
        now = self._clock().astimezone(UTC).isoformat()
        if kind is RecordKind.FORECAST:
            # The LOG's clock decides whether a forecast is genuinely prospective; the caller
            # cannot back-date it. Every claim window must start strictly after today (UTC).
            today = datetime.fromisoformat(now).date()
            for c in payload.get("claims", []):
                if date.fromisoformat(c["window_start"]) <= today:
                    raise ValueError(
                        f"claim '{c['claim_id']}' window starts {c['window_start']}, not strictly "
                        f"after the log date {today}: this would be a retrospective record, "
                        "not a forecast")
            if not payload.get("claims"):
                raise ValueError("a forecast must contain at least one claim")
            for c in payload["claims"]:
                hit = FORBIDDEN_CLAIM_TERMS.search(
                    f"{c.get('statement', '')} {c.get('observable_criteria', '')}")
                if hit:
                    raise ValueError(
                        f"claim '{c['claim_id']}' mentions '{hit.group(0)}': this system does not "
                        "log forecasts about death, serious illness, accidents, divorce, "
                        "pregnancy or financial ruin")
        h = _digest(seq, kind.value, now, payload, self.head)
        e = LogEntry(seq=seq, kind=kind, written_at=now, payload=payload, prev_hash=self.head, hash=h)
        if self.entries and now < self.entries[-1].written_at:
            raise ValueError("clock went backwards; refusing to append out-of-order record")
        self.entries.append(e)
        if self.path:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(e.model_dump_json() + "\n")
        return e

    def verify(self) -> None:
        prev = GENESIS
        for i, e in enumerate(self.entries):
            if e.seq != i or e.prev_hash != prev:
                raise ValueError(f"log chain broken at entry {i}")
            if _digest(e.seq, e.kind.value, e.written_at, e.payload, e.prev_hash) != e.hash:
                raise ValueError(f"log entry {i} has been altered")
            prev = e.hash


class ForecastClaim(BaseModel):
    """A single, checkable statement attached to a forecast, defined BEFORE the outcome."""

    model_config = ConfigDict(frozen=True)
    claim_id: str
    category: str
    window_start: date
    window_end: date
    statement: str  # what would count as the claimed development
    observable_criteria: str  # how an outside observer could judge it, in advance
    direction: str = "occurs"  # occurs | does_not_occur
    base_rate_note: str = ""  # honest context, e.g. how common this is in any window

    @model_validator(mode="after")
    def _window(self):
        if self.category not in EVENT_CATEGORIES:
            raise ValueError(f"unknown category '{self.category}'")
        if self.window_end < self.window_start:
            raise ValueError("window_end precedes window_start")
        if not self.observable_criteria.strip():
            raise ValueError("a forecast claim must state observable criteria in advance")
        return self
