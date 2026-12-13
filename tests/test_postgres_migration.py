"""Run the PostgreSQL migration against a real, throwaway PostgreSQL in Docker.

Skipped when Docker (or the image) is unavailable, so the normal suite never depends on it. CI
runs it (the runner has Docker). It tests the SCHEMA only: the application itself still uses
SQLite, and there is no Postgres driver or store backend in this project.

History: the first run of these checks against PostgreSQL 16 found two defects in the migration
as written: TRUNCATE emptied the "append-only" prediction log, and a JSONB payload column rewrote
numbers (1e21 -> 1000000000000000000000) so the hash chain no longer verified.
"""
import json
import shutil
import subprocess
import time
import uuid

import pytest

from rishidrishti.analysis.events import RecordKind, RecordLog, _digest
from rishidrishti.api.store import MIGRATIONS_DIR

IMAGE = "postgres:16-alpine"
MIGRATION = MIGRATIONS_DIR / "0001_initial.postgres.sql"


def _docker_ok() -> bool:
    if shutil.which("docker") is None:
        return False
    try:
        r = subprocess.run(["docker", "info"], capture_output=True, timeout=30, check=False)
        return r.returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


pytestmark = pytest.mark.skipif(not _docker_ok(), reason="docker not available")


class PG:
    def __init__(self, name: str) -> None:
        self.name = name

    def sql(self, text: str, *, check: bool = True):
        r = subprocess.run(["docker", "exec", "-i", "-e", "PGCLIENTENCODING=UTF8", self.name, "psql", "-U",
                            "postgres", "-d", "rd", "-X", "-At", "-v", "ON_ERROR_STOP=1", "-f", "-"],
                           input=text, capture_output=True, text=True, encoding="utf-8", check=False)
        if check and r.returncode != 0:
            raise AssertionError(r.stderr)
        return r

    def fails(self, text: str, match: str) -> None:
        r = self.sql(text, check=False)
        assert r.returncode != 0, f"expected failure containing {match!r}, but it succeeded"
        assert match in r.stderr, r.stderr


def _ready(name: str) -> bool:
    return subprocess.run(["docker", "exec", name, "pg_isready", "-U", "postgres", "-d", "rd"],
                          capture_output=True, check=False).returncode == 0


@pytest.fixture(scope="module")
def pg():
    name = f"rd_pgtest_{uuid.uuid4().hex[:8]}"
    have = subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True, check=False)
    if have.returncode != 0 and subprocess.run(["docker", "pull", IMAGE], capture_output=True,
                                             check=False).returncode != 0:
        pytest.skip(f"cannot obtain {IMAGE}")
    # No published port and a random password: reachable only through `docker exec`.
    subprocess.run(["docker", "run", "-d", "--rm", "--name", name, "-e", f"POSTGRES_PASSWORD={uuid.uuid4().hex}",
                    "-e", "POSTGRES_DB=rd", IMAGE], capture_output=True, check=True)
    try:
        for _ in range(90):
            if _ready(name):
                time.sleep(2)  # the image restarts once after init; wait it out and re-check
                if _ready(name):
                    break
            time.sleep(1)
        else:
            pytest.fail("postgres did not become ready")
        yield PG(name)
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, check=False)


@pytest.fixture(scope="module")
def migrated(pg):
    pg.sql(MIGRATION.read_text(encoding="utf-8"))
    return pg


P1 = "11111111-1111-1111-1111-111111111111"


def test_migration_applies_and_is_idempotent(pg):
    pg.sql(MIGRATION.read_text(encoding="utf-8"))
    pg.sql(MIGRATION.read_text(encoding="utf-8"))  # a second run must not fail
    tables = set(pg.sql("select table_name from information_schema.tables where table_schema='public'")
                 .stdout.split())
    assert {"schema_migrations", "profiles", "events", "audit_log", "prediction_log"} <= tables


def test_constraints_and_cascade(migrated):
    pg = migrated
    pg.sql(f"INSERT INTO profiles VALUES ('{P1}','p','\\x00','v1',now(),'2030-01-01',now());"
           f"INSERT INTO events VALUES ('22222222-2222-2222-2222-222222222222','{P1}','travel','2015-03-01',"
           "NULL,'exact','\\x01',now());")
    pg.fails("INSERT INTO events VALUES ('33333333-3333-3333-3333-333333333333',"
             "'99999999-9999-9999-9999-999999999999','travel','2015-03-01',NULL,'exact','\\x01',now());",
             "foreign key")
    pg.sql(f"DELETE FROM profiles WHERE id='{P1}'")
    assert pg.sql("select count(*) from events").stdout.strip() == "0"  # ON DELETE CASCADE


def _row(seq, h, kind="prospective_forecast", payload="{}"):
    return (f"INSERT INTO prediction_log VALUES ({seq},'{kind}',now(),'{payload}',repeat('0',64),"
            f"repeat('{h}',64));")


def test_prediction_log_checks_and_uniqueness(migrated):
    pg = migrated
    pg.sql(_row(1, "a"))
    pg.fails(_row(2, "b", kind="bogus"), "check constraint")
    pg.fails(_row(3, "a"), "unique")


@pytest.mark.parametrize("statement", [
    "UPDATE prediction_log SET prev_hash=repeat('9',64) WHERE seq=1",
    "DELETE FROM prediction_log WHERE seq=1",
    "TRUNCATE prediction_log",
    "TRUNCATE prediction_log, events",
])
def test_prediction_log_is_append_only_including_truncate(migrated, statement):
    """TRUNCATE is the one row-level triggers miss (regression for the defect found on first run)."""
    pg = migrated
    pg.sql(_row(1, "a"), check=False)  # ensure the row exists even if test order changes
    pg.fails(statement, "append-only")
    assert int(pg.sql("select count(*) from prediction_log where seq=1").stdout) == 1


def _lit(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def test_hash_chain_survives_a_round_trip_through_postgres(migrated):
    """Real RecordLog entries, including awkward numbers, must verify after storage and retrieval."""
    pg = migrated
    log = RecordLog()
    payloads = [
        {"claim": "x", "p": 0.1 + 0.2, "base_rate": 1 / 3, "n": 12, "nested": {"z": [3, 1, 2], "a": None, "ok": True}},
        {"text": "Śani mahādaśā – “quote” it's", "big": 2**53 + 1, "neg": -0.000001234, "tiny": 5e-324},
        # The cases JSONB corrupted: large floats whose repr uses an exponent.
        {"k3": 1e21, "huge": 1.7976931348623157e308, "k": 1.0, "k2": 100.0},
    ]
    for p in payloads:
        log.append(RecordKind.RETROSPECTIVE, p)
    for e in log.entries:
        pg.sql(f"INSERT INTO prediction_log VALUES ({e.seq + 100},{_lit(e.kind.value)},{_lit(e.written_at)},"
               f"{_lit(json.dumps(e.payload, ensure_ascii=False))},{_lit(e.prev_hash)},{_lit(e.hash)});")
    out = pg.sql("select seq-100, payload from prediction_log where seq>=100 order by seq").stdout.splitlines()
    assert len(out) == len(log.entries)
    for e, line in zip(log.entries, out, strict=True):
        seq, payload = line.split("|", 1)
        assert int(seq) == e.seq
        assert _digest(e.seq, e.kind.value, e.written_at, json.loads(payload), e.prev_hash) == e.hash


def test_jsonb_would_have_broken_the_chain():
    """Pins WHY payload is TEXT; needs no database."""
    original = {"k3": 1e21}
    as_jsonb = json.loads('{"k3": 1000000000000000000000}')  # what PostgreSQL JSONB printed back
    assert original == as_jsonb  # equal as Python values...
    assert _digest(0, "k", "t", original, "p") != _digest(0, "k", "t", as_jsonb, "p")  # ...different hash


def test_migration_text_uses_text_payload_and_truncate_trigger():
    sql = MIGRATION.read_text(encoding="utf-8")
    line = next(ln for ln in sql.splitlines() if ln.strip().startswith("payload"))
    assert "TEXT" in line and "JSONB" not in line.upper()
    assert "BEFORE TRUNCATE" in sql
