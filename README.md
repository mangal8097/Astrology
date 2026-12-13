# RishiDrishti

An auditable research platform that treats classical Jyotisha as a *traditional interpretive
framework*: deterministic astronomy, cited rules, conditional forecasts, and honest empirical testing.
It does **not** claim astrology has scientifically established predictive power, and nothing in this
repository is evidence that it does.

## Install (Windows PowerShell or any shell)
```
python -m pip install -e ".[dev,api]"
python scripts/fetch_ephemeris.py        # downloads JPL DE440s (32 MB, public domain), checks its SHA-256
python -m pytest -q                      # ~2 minutes; 260+ tests
```
Python >= 3.11. Optional: Node (only for `scripts/smoke_ui.py`), Docker (see caveats below).

## Run the API and UI
```
$env:RISHIDRISHTI_API_KEY  = "<16+ character secret>"
$env:RISHIDRISHTI_DATA_KEY = python -c "from rishidrishti.api.store import generate_key; print(generate_key())"
python -m rishidrishti.api.serve         # http://127.0.0.1:8000  (UI at /, OpenAPI at /docs)
```
Keep the data key: losing it makes stored profiles unreadable.

## Modes
| Mode | How |
|---|---|
| A Natal chart | `POST /v1/chart`, UI at `/` |
| B Historical analysis | `POST /v1/analyze` with `events` |
| C Future forecast | `POST /v1/analyze` with `forecast_category` + `forecast_period` |
| D Scripture verification | `GET /v1/scripture/search?q=...` (returns only registry records; none are verified yet) |
| E Research lab | `POST /v1/lab/run`: retrospective permutation test of the fixed indicator set on data you supply (max 20 persons, 300 controls, 5000 permutations, 4000 scored dates; stateless, stores nothing). The **prospective** half (pre-registered forecasts and scoring) is library-only: `forecast.engine` + `validation.scoring`, no endpoint. |
| F Comparative traditions | **Planned**, not implemented (only Lahiri / Parashari-style rules exist) |
| G Explain every calculation | `provenance` block of every response; raw JSON in the UI |

## Layout
```
src/rishidrishti/
  astronomy/   ephemeris (JPL DE440s via Skyfield), ayanamsha, time, panchanga, ascendant
  chart/       vargas, dignity, drishti, Vimshottari dasha, chart builder, birth-time sweep
  knowledge/   source/citation integrity model, registry, retrieval, seed rules (all unverified)
  rules/       rule DSL, three-valued evaluator, engine with conflict reporting
  analysis/    transits, hash-chained record log, fixed indicators, retrospective analysis
  forecast/    conditional forecasts, refusals, log registration
  validation/  statistics, validation lab, outcome scoring, contradiction auditor
  agents/      nine-role orchestration, LLM abstraction (template / Ollama / OpenAI-compatible)
  api/         FastAPI app, SQLite store (encrypted, consent, retention), entry point
src/rishidrishti/api/migrations/  SQLite schema (used by the app) and PostgreSQL schema (tested on 16.16; no app backend)
src/rishidrishti/api/ui/  single-page chart viewer (served at /)
docs/          architecture, limitations, policies, security
samples/       generated outputs (synthetic people only)
```

## Known gaps (read `docs/known_limitations.md` and `docs/ROADMAP.md`)
- **No scripture text is bundled and no rule has a verified citation.**
- Only the Lahiri ayanamsha, whole-sign houses, and 8 divisional charts are implemented.
- No dense-vector retrieval, no job queue, no PostgreSQL runtime.
- **Docker**: the image builds, its tests pass, and the service was run hardened (read-only filesystem, no capabilities, non-root), checked for auth and for encrypted data surviving a restart. That was on one machine (Docker 29.5, linux/amd64). The **PostgreSQL** schema was applied and tested on 16.16 (that found and fixed two defects), but the app has no Postgres backend: it uses SQLite only. The UI was only tested against a DOM stub, not a real browser.
- CI (GitHub Actions) runs lint and tests but does not build the Docker image yet.
- The validation lab has been calibrated on **synthetic** data only. No real-world accuracy figure exists.
