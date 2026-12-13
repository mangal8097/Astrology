-- RishiDrishti schema v1 (PostgreSQL 14+).
-- STATUS: written but NOT executed in this project's CI (no PostgreSQL available on the dev machine).
-- It mirrors 0001_initial.sqlite.sql, which IS tested. Run against a scratch database first.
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
    payload    JSONB NOT NULL,
    prev_hash  CHAR(64) NOT NULL,
    hash       CHAR(64) NOT NULL UNIQUE
);
CREATE OR REPLACE FUNCTION prediction_log_immutable() RETURNS trigger AS $$
BEGIN RAISE EXCEPTION 'prediction_log is append-only'; END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS prediction_log_no_update ON prediction_log;
CREATE TRIGGER prediction_log_no_update BEFORE UPDATE OR DELETE ON prediction_log
FOR EACH ROW EXECUTE FUNCTION prediction_log_immutable();
