-- RishiDrishti schema v1 (PostgreSQL; tested on 16.16 only)
-- STATUS: executed against PostgreSQL 16.16 (docker, postgres:16-alpine) in a scratch database: applies cleanly,
-- is idempotent, and the constraints, cascade and append-only triggers behave as tested in
-- tests/test_postgres_migration.py. NOT verified: other Postgres versions, and any application
-- runtime on Postgres (the app itself only uses SQLite; there is no Postgres driver or store backend).
CREATE TABLE IF NOT EXISTS schema_migrations (
    version     TEXT PRIMARY KEY,
    applied_at  TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS profiles (
    id               UUID PRIMARY KEY,
    label            TEXT NOT NULL,
    birth_ciphertext BYTEA NOT NULL,
    consent_version  TEXT NOT NULL,
    consent_at       TIMESTAMPTZ NOT NULL,
    retention_until  DATE NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS events (
    id             UUID PRIMARY KEY,
    profile_id     UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    category       TEXT NOT NULL,
    start_date     DATE NOT NULL,
    end_date       DATE,
    date_certainty TEXT NOT NULL DEFAULT 'exact',
    detail_ciphertext BYTEA NOT NULL,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_events_profile ON events(profile_id);

CREATE TABLE IF NOT EXISTS audit_log (
    id         BIGSERIAL PRIMARY KEY,
    at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    actor      TEXT NOT NULL,
    action     TEXT NOT NULL,
    profile_id UUID,
    detail     TEXT
);

CREATE TABLE IF NOT EXISTS prediction_log (
    seq        BIGINT PRIMARY KEY,
    kind       TEXT NOT NULL CHECK (kind IN ('prospective_forecast','retrospective_interpretation')),
    written_at TIMESTAMPTZ NOT NULL,
    -- TEXT, not JSONB: the hash chain is computed over the payload's exact JSON serialisation. JSONB
    -- rewrites numbers (a float such as 1e21 comes back as the integer 1000000000000000000000, and
    -- 1.797e308 as a 309-digit integer), which changes the hash and breaks verification. Found by
    -- round-tripping real log entries through PostgreSQL 16. SQLite stores TEXT as well.
    payload    TEXT NOT NULL,
    prev_hash  CHAR(64) NOT NULL,
    hash       CHAR(64) NOT NULL UNIQUE
);
CREATE OR REPLACE FUNCTION prediction_log_immutable() RETURNS trigger AS $$
BEGIN RAISE EXCEPTION 'prediction_log is append-only'; END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS prediction_log_no_update ON prediction_log;
CREATE TRIGGER prediction_log_no_update BEFORE UPDATE OR DELETE ON prediction_log
FOR EACH ROW EXECUTE FUNCTION prediction_log_immutable();
-- Row-level triggers do NOT fire for TRUNCATE, which would silently empty the log. It needs its own
-- statement-level trigger (found by running this file against PostgreSQL 16; SQLite has no TRUNCATE).
DROP TRIGGER IF EXISTS prediction_log_no_truncate ON prediction_log;
CREATE TRIGGER prediction_log_no_truncate BEFORE TRUNCATE ON prediction_log
FOR EACH STATEMENT EXECUTE FUNCTION prediction_log_immutable();
