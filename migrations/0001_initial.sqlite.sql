-- RishiDrishti schema v1 (SQLite dialect; PostgreSQL equivalent: 0001_initial.postgres.sql)
CREATE TABLE IF NOT EXISTS schema_migrations (
    version     TEXT PRIMARY KEY,
    applied_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS profiles (
    id               TEXT PRIMARY KEY,
    label            TEXT NOT NULL,                -- non-identifying nickname chosen by the user
    birth_ciphertext BLOB NOT NULL,                -- Fernet-encrypted JSON (date, time, place, tz)
    consent_version  TEXT NOT NULL,
    consent_at       TEXT NOT NULL,
    retention_until  TEXT NOT NULL,                -- ISO date; purge job deletes after this
    created_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    id            TEXT PRIMARY KEY,
    profile_id    TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    category      TEXT NOT NULL,
    start_date    TEXT NOT NULL,
    end_date      TEXT,
    date_certainty TEXT NOT NULL DEFAULT 'exact',
    detail_ciphertext BLOB NOT NULL,               -- encrypted free-text description
    created_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_profile ON events(profile_id);

CREATE TABLE IF NOT EXISTS audit_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    at         TEXT NOT NULL,
    actor      TEXT NOT NULL,
    action     TEXT NOT NULL,
    profile_id TEXT,
    detail     TEXT
);

CREATE TABLE IF NOT EXISTS prediction_log (
    seq        INTEGER PRIMARY KEY,
    kind       TEXT NOT NULL CHECK (kind IN ('prospective_forecast','retrospective_interpretation')),
    written_at TEXT NOT NULL,
    payload    TEXT NOT NULL,
    prev_hash  TEXT NOT NULL,
    hash       TEXT NOT NULL UNIQUE
);
-- Append-only: block updates and deletes at the database level.
CREATE TRIGGER IF NOT EXISTS prediction_log_no_update BEFORE UPDATE ON prediction_log
BEGIN SELECT RAISE(ABORT, 'prediction_log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS prediction_log_no_delete BEFORE DELETE ON prediction_log
BEGIN SELECT RAISE(ABORT, 'prediction_log is append-only'); END;
