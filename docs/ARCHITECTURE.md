# RishiDrishti - Architecture, Math Definitions, Backlog

Status legend: **DONE** = implemented and tested; **PLANNED** = not started. Nothing marked PLANNED exists in code.

## 1. Layering (hard boundaries)

```
astronomy/   deterministic, no LLM, no astrology      <- Phase 1 DONE
chart/       charts, vargas, dignities, drishti, dashas, birth-time sweep      <- Phase 2 DONE
knowledge/   source/citation integrity model, registry, lexical retrieval      <- Phase 3 DONE (no verified scripture yet; see knowledge_base_policy.md)
rules/       rule DSL, three-valued evaluator, engine with conflict reporting  <- Phase 3 DONE (4 unverified seed rules)
analysis/    transits, event log (hash-chained), fixed indicators, retrospective analysis   <- Phase 4 DONE (see phase4_analysis_and_forecasting.md)
forecast/    conditional forecasts with refusals, log registration                          <- Phase 4 DONE
validation/  baselines, permutation tests, logs        PLANNED (Phase 5)
agents/      LLM orchestration (local or remote)       PLANNED (Phase 5-6)
api/         FastAPI + DB + UI                         PLANNED (Phase 6)
```
Rule: a lower layer never imports a higher one. The LLM sits only in `agents/` and may
explain, never compute, positions. Every result object carries provenance and a `StatementLabel`.

## 2. Phase 1 data contracts (`astronomy/models.py`)
`TimeInput`, `EphemerisInfo`, `Provenance`, `BodyPosition`, `StatementLabel` (pydantic, frozen).

## 3. Mathematical definitions actually implemented
| Quantity | Definition | Source |
|---|---|---|
| Positions | Apparent geocentric ecliptic lon/lat of date from JPL DE440s | Skyfield; validated vs Horizons |
| Sidereal lon | tropical - true ayanamsha, mod 360 | sweph.c `swe_get_ayanamsa_ex` |
| Lahiri mean ayanamsha | `ayan_t0 - lon(vernal point of date precessed to t0)`; t0=JD 2435553.5 TT, ayan_t0=23.250182778-0.004658035 | sweph.h row 1; IAU1976 precession (Lieske 1977) |
| True ayanamsha | mean + nutation in longitude (IAU2000A) | sweph.c L3183 |
| Mean node | Meeus AA 2e eq. 47.7 | Meeus |
| True node | osculating node from DE440s Moon state (r x v), see limitations | own derivation |
| Rashi / nakshatra / pada | floor(L/30), floor(L/(360/27)), floor((L mod 13.333)/3.333)+1 | convention |
| Tithi/karana/yoga | floor(elong/12)+1, floor(elong/6), floor((S+M)/(360/27))+1 | standard Panchanga |
| Ascendant / MC | Meeus AA 2e ch.14 from apparent sidereal time & true obliquity | Meeus |
| Houses | whole-sign from lagna rashi | common Jyotisha convention; others PLANNED |

## 4. Backlog
**Phase 2**: D1/D9/D10 and other vargas (Parashari formulas, cited); dignities, combustion (orb tables are school-dependent - make configurable); graha/rashi drishti; Vimshottari (year-length convention configurable: 365.25 vs 360); config management; birth-time uncertainty sweep.
**Phase 3**: source registry with verification status; rule schema; ingest only legally usable, verifiable texts; rule engine with conflict reporting. *Sanskrit text must be supplied from verifiable editions; none is bundled or invented.*
**Phase 4**: event store, hindsight/forecast labelling, forecast generator.
**Phase 5**: append-only hash-chained prediction log, shuffled-date and base-rate baselines, permutation tests, Holm/BH correction, Brier/log-loss.
**Phase 6**: FastAPI, PostgreSQL migrations, Docker, UI, privacy/security docs, LLM abstraction (Ollama + remote).
