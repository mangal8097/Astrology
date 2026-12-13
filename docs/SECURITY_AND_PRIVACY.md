# Security and privacy

Birth details plus life events are sensitive personal data. This document states what is enforced in
code (with tests), what is only documented, and what is out of scope.

## Enforced in code (tested)
| Control | Where | Test |
|---|---|---|
| API refuses to start without a 16+ character key | `api/app.py` | `test_api_refuses_to_start_without_strong_key` |
| Constant-time key comparison, 401 otherwise | `api/app.py` | `test_api_auth` |
| Per-key sliding-window rate limit (default 60/min) | `api/app.py` | `test_rate_limiter`, `test_api_rate_limit_end_to_end` |
| No profile stored without explicit consent (version + timestamp recorded) | `api/store.py` | `test_consent_required_and_data_encrypted_at_rest` |
| Birth data and event text encrypted at rest (Fernet) | `api/store.py` | same; ciphertext checked for plaintext leakage |
| Store will not start without a key (no silent auto-generated key that could strand data) | `api/store.py` | `test_store_requires_key_and_runs_migrations` |
| Wrong key cannot read data | `api/store.py` | `test_wrong_key_cannot_read` |
| Right to erasure, cascading to events; audited | `api/store.py` | `test_erasure_cascades_and_is_audited` |
| Retention limit with purge job | `api/store.py` | `test_retention_purge` |
| Audit log of access (actor + action; no plaintext) | `api/store.py` | `test_erasure_cascades_and_is_audited` |
| Forecast log holds no personal data (no place, coordinates, birth date) | `forecast/engine.py` | `test_forecast_payloads_in_log_hold_no_personal_data` |
| Prediction log is append-only at the DB level (triggers) | `src/rishidrishti/api/migrations/` | `test_db_prediction_log_is_append_only` |
| PII stripped before anything is sent to an LLM; outputs verified against the facts | `agents/llm.py` | `test_explain_never_sends_pii_to_provider`, grounding tests |
| Errors return 422 with a message, never a stack trace | `api/app.py` | `test_api_validation_errors_are_422_without_stack_traces` |
| UI built with DOM text nodes (no `innerHTML`); CSP, `nosniff`, `no-store` headers | `api/ui/`, `api/app.py` | `scripts/smoke_ui.py` |
| Thread-safe DB access | `api/store.py` | `test_store_is_safe_under_concurrent_threads` |
| Container: non-root, read-only filesystem, all capabilities dropped, loopback-only port | `Dockerfile`, `docker-compose.yml` | **not tested** (see below) |

## Not enforced / honest limits
- **Single shared API key, no per-user accounts.** Anyone holding the key can read every profile. Do not
  expose this to multiple mutually untrusting users without adding real authentication and per-profile
  authorisation. This is the largest gap.
- **Encryption at rest does not protect a running process.** Data and the key are in memory while in use.
  The key must be supplied via environment/secret manager and never committed.
- **No key rotation tooling.** Changing `RISHIDRISHTI_DATA_KEY` makes existing data unreadable.
- **No TLS in the app.** Run it behind a TLS-terminating proxy; the compose file binds to loopback only.
- **Rate limiting is per-process.** Multiple instances need a gateway-level limiter.
- **The event description is encrypted, but `category` and dates are plaintext** (needed for queries).
- **SQLite file permissions and backups are the operator's responsibility.**
- **PostgreSQL migration and Docker files were never executed** (no PostgreSQL or running Docker daemon on
  the dev machine). Treat them as drafts and test them in a scratch environment first.
- **LLM network providers (Ollama, OpenAI-compatible) were tested only against mock transports.** Using a
  remote provider sends the redacted facts bundle to that provider; prefer a local model for sensitive use.
- **The prediction log's hash chain proves consistency, not honesty** (see `phase4_analysis_and_forecasting.md`).
- Redaction removes a fixed list of keys; it cannot detect personal data hidden in other values.
- No formal threat model, penetration test, or compliance review (GDPR/DPDP etc.) has been done.

## Safe-use constraints built into the product
No forecasts of death, serious illness, accidents, divorce, pregnancy or financial ruin (refused at the
forecast engine and again at the log); no numerical probabilities; every report carries the
traditional-framework disclaimer.
