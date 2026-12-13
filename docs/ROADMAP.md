# Roadmap and status

"Done" means implemented and covered by an automated test. Everything else is planned and unclaimed.

## Done
Phase 1 astronomy (JPL DE440s, Lahiri, Panchanga, ascendant, sunrise); Phase 2 charts (8 vargas,
dignity, drishti, Vimshottari, birth-time sweep); Phase 3 knowledge/rule framework (integrity model,
DSL, evaluator, engine, lexical retrieval); Phase 4 transits, hash-chained log, fixed indicators,
retrospective analysis, forecasts with refusals; Phase 5 validation lab, statistics, outcome scoring,
contradiction auditor, multiple-comparison control; Phase 6 API, encrypted store, LLM layer,
multi-agent pipeline, UI, migrations, deployment drafts.

## Not done (planned, in rough priority order)
1. **Verified sources.** Ingest lawful editions (BPHS, Brihat Samhita, Jaimini Sutras, Aryabhatiya, Surya
   Siddhanta) with real locators; attach to rules; mark verified only after human checking. Until then
   the knowledge base is scaffolding with unsourced placeholders.
2. **Real-data validation.** Collect consented, dated event histories and pre-register hypotheses before
   looking. The lab is calibrated on synthetic data only.
3. **Authentication and authorisation** beyond a single shared key; key rotation; threat model.
4. **More ayanamshas** (Raman, Krishnamurti, Fagan-Bradley need Newcomb-precession handling) and an
   independent check of the Lahiri implementation against Swiss Ephemeris output (blocked locally by an
   application-control policy).
5. ~~Independent reference test for the true lunar node~~ - **done** (Horizons, `tests/test_true_node_vs_horizons.py`); it found and fixed a double-precession bug. Still open: comparison with Swiss Ephemeris output.
6. **More vargas** (D16-D60), other house systems, graded drishti, Jaimini dashas/karakas, ashtakavarga.
7. **Mode F comparative traditions.** Mode E now has `POST /v1/lab/run` (retrospective only). Still open: HTTP endpoints for the prospective half (forecast log, outcome recording, scoring) and any cross-request count of hypotheses tried (the endpoint is stateless, so repeated variants are invisible to it).
8. **Dense-vector retrieval** and Sanskrit-aware tokenisation (only worthwhile once real text exists).
9. **PostgreSQL runtime** (a driver and a store backend; the schema itself is now tested on 16.16) and a **job queue**. Done: GitHub Actions CI with a Docker job.
10. **Birth-time rectification** with explicit overfitting controls (deliberately not implemented).
11. **Wire the rule engine into forecasts**, after measuring each rule's base rate.
12. **Browser testing of the UI** (currently exercised only against a DOM stub).
13. Ruff style findings (a handful of non-behavioural lint items) and the upstream NumPy deprecation warning.
