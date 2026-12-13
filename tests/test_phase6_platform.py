import json
import sqlite3
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from rishidrishti.agents import llm
from rishidrishti.agents.orchestrator import (
    BirthRequest,
    CaseFile,
    ChiefSynthesisAgent,
    SectionLocked,
    run_pipeline,
)
from rishidrishti.analysis.events import RecordKind, RecordLog
from rishidrishti.api.app import RateLimiter, create_app
from rishidrishti.api.store import ConsentRequired, NotFound, Store, generate_key

KEY = "k" * 24
H = {"X-API-Key": KEY}
BIRTH = {"local_datetime": "1990-06-15T12:00:00", "latitude": 28.6139, "longitude": 77.2090,
         "tz_name": "Asia/Kolkata"}


@pytest.fixture()
def store():
    return Store(":memory:", key=generate_key())


@pytest.fixture()
def client(store):
    return TestClient(create_app(KEY, store))


# ------------------------------------------------------------------ store: privacy
def test_store_requires_key_and_runs_migrations(store):
    with pytest.raises(ValueError, match="encryption key"):
        Store(":memory:", key=None)
    assert store.db.execute("SELECT version FROM schema_migrations").fetchone()[0] == "0001_initial"
    assert store.migrate() == []  # idempotent


def test_consent_required_and_data_encrypted_at_rest(store):
    with pytest.raises(ConsentRequired):
        store.create_profile("x", {"place": "Delhi"}, consent=False, actor="t")
    pid = store.create_profile("nick", {"local": "1990-06-15T12:00", "place": "Delhi"}, consent=True, actor="t")
    raw = store.db.execute("SELECT birth_ciphertext FROM profiles WHERE id=?", (pid,)).fetchone()[0]
    assert b"Delhi" not in raw and b"1990" not in raw
    assert store.get_birth(pid, "t")["place"] == "Delhi"
    eid = store.add_event(pid, "travel", date(2019, 3, 1), "went to PRIVATE-PLACE", actor="t")
    raw_ev = store.db.execute("SELECT detail_ciphertext FROM events WHERE id=?", (eid,)).fetchone()[0]
    assert b"PRIVATE-PLACE" not in raw_ev
    assert store.list_events(pid, "t")[0]["description"] == "went to PRIVATE-PLACE"


def test_wrong_key_cannot_read(tmp_path):
    path = tmp_path / "d.db"
    s1 = Store(path, key=generate_key())
    pid = s1.create_profile("a", {"x": 1}, consent=True, actor="t")
    s1.db.close()
    s2 = Store(path, key=generate_key())
    with pytest.raises(ValueError, match="cannot decrypt"):
        s2.get_birth(pid, "t")


def test_erasure_cascades_and_is_audited(store):
    pid = store.create_profile("a", {"x": 1}, consent=True, actor="u")
    store.add_event(pid, "travel", date(2020, 1, 1), "d", actor="u")
    store.delete_profile(pid, "u")
    assert store.db.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0
    with pytest.raises(NotFound):
        store.get_birth(pid, "u")
    with pytest.raises(NotFound):
        store.delete_profile(pid, "u")
    acts = [a["action"] for a in store.audit_entries()]
    assert acts[:2] == ["create_profile", "add_event"] and "delete_profile" in acts
    assert all("x" not in (a["detail"] or "x")[1:] for a in store.audit_entries())  # no plaintext in audit


def test_retention_purge():
    now = [datetime(2026, 1, 1, tzinfo=UTC)]
    s = Store(":memory:", key=generate_key(), clock=lambda: now[0])
    keep = s.create_profile("k", {"a": 1}, consent=True, actor="t", retention_days=400)
    drop = s.create_profile("d", {"a": 1}, consent=True, actor="t", retention_days=30)
    now[0] += timedelta(days=60)
    assert s.purge_expired() == 1
    assert s.get_birth(keep, "t") and pytest.raises(NotFound, s.get_birth, drop, "t")
    with pytest.raises(ValueError):
        s.create_profile("z", {}, consent=True, actor="t", retention_days=0)


def test_db_prediction_log_is_append_only(store):
    log = RecordLog(clock=lambda: datetime(2026, 1, 1, tzinfo=UTC))
    e = log.append(RecordKind.RETROSPECTIVE, {"a": 1})
    store.log_append(e.model_dump(mode="json"))
    assert store.log_entries()[0]["hash"] == e.hash
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        store.db.execute("UPDATE prediction_log SET payload='{}'")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        store.db.execute("DELETE FROM prediction_log")
    with pytest.raises(sqlite3.IntegrityError):
        store.db.execute("INSERT INTO prediction_log VALUES (5,'bogus','t','{}','p','h')")


def test_postgres_migration_mirrors_sqlite_tables():
    from rishidrishti.api.store import MIGRATIONS_DIR
    d = MIGRATIONS_DIR  # the same location the running service reads (works installed or from source)
    lite = (d / "0001_initial.sqlite.sql").read_text()
    pg = (d / "0001_initial.postgres.sql").read_text()
    for table in ("profiles", "events", "audit_log", "prediction_log", "schema_migrations"):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in lite and f"CREATE TABLE IF NOT EXISTS {table}" in pg
    assert "NOT EXECUTED" not in lite  # sanity
    # The status header must match reality: it was executed on PostgreSQL 16.16 (tests/test_postgres_migration.py),
    # and it must still say what is NOT verified rather than claiming general PostgreSQL support.
    header = pg.split("CREATE TABLE", 1)[0]
    assert "executed against PostgreSQL 16.16" in header and "NOT verified" in header
    assert "NOT executed" not in header  # the old, now-false claim


# ------------------------------------------------------------------ llm grounding
FACTS = {"lagna_rashi": 4, "lagna_sidereal_deg": 145.7003, "rules_fired": 2}


def test_grounded_text_passes_and_invented_numbers_fail():
    llm.verify_grounded("Lagna rashi 4 at 145.7003 degrees; 2 rules fired.", FACTS)
    llm.verify_grounded("Lagna is near 145.70 degrees.", FACTS)  # rounding of a known float is allowed
    with pytest.raises(llm.UngroundedOutput, match="numbers"):
        llm.verify_grounded("Saturn is at 263.2 degrees.", FACTS)
    with pytest.raises(llm.UngroundedOutput):
        llm.verify_grounded("This happened on 2024-05-01.", FACTS)


def test_invented_rule_id_rejected():
    facts = {"fired": ["yoga.gaja_kesari.v1"]}
    llm.verify_grounded("yoga.gaja_kesari.v1 holds", facts)
    with pytest.raises(llm.UngroundedOutput, match="ids"):
        llm.verify_grounded("yoga.raja.v9 holds", facts)


def test_redact_strips_pii_recursively():
    assert llm.redact({"name": "A", "x": [{"email": "e", "k": 1}], "lagna": 4}) == {"x": [{"k": 1}], "lagna": 4}


class Fake:
    name = "fake"

    def __init__(self, out): self.out, self.seen = out, []

    def complete(self, system, prompt):
        self.seen.append(prompt)
        return self.out


def test_explain_uses_grounded_model_output_else_falls_back():
    good = Fake("Lagna rashi 4 with 2 rules fired.")
    text, used = llm.explain(good, FACTS)
    assert used == "fake" and "rashi 4" in text
    bad = Fake("Mars sits at 91.5 degrees.")
    text2, used2 = llm.explain(bad, FACTS)
    assert "fallback" in used2 and "91.5" not in text2  # hallucination never reaches the report


def test_explain_never_sends_pii_to_provider():
    p = Fake("rashi 4")
    llm.explain(p, {"lagna_rashi": 4, "name": "Jane Doe", "email": "j@x.com", "place": "Delhi"})
    sent = p.seen[0]
    assert "Jane" not in sent and "j@x.com" not in sent and "Delhi" not in sent


def test_ollama_and_openai_providers_with_mock_transports():
    captured = {}

    def ollama_transport(url, body):
        captured["o"] = (url, body)
        return {"response": "ok 4"}

    o = llm.OllamaProvider("llama3", transport=ollama_transport)
    assert o.complete("s", "p") == "ok 4"
    assert captured["o"][0].endswith("/api/generate") and captured["o"][1]["options"]["temperature"] == 0

    def oa_transport(url, body, headers):
        captured["a"] = (url, headers)
        return {"choices": [{"message": {"content": "hi 4"}}]}

    a = llm.OpenAICompatProvider("m", "http://x:8000", api_key="sekret", transport=oa_transport)
    assert a.complete("s", "p") == "hi 4"
    assert captured["a"][0] == "http://x:8000/v1/chat/completions"
    assert captured["a"][1] == {"Authorization": "Bearer sekret"}

    def boom(url, body):
        raise ConnectionError("down")

    with pytest.raises(llm.LLMError):
        llm.OllamaProvider("m", transport=boom).complete("s", "p")
    _text, used = llm.explain(llm.OllamaProvider("m", transport=boom), FACTS)
    assert "fallback" in used  # local model down -> deterministic template, no cloud needed


# ------------------------------------------------------------------ agents
def _birth():
    return BirthRequest(local=datetime(1990, 6, 15, 12), lat=28.6139, lon=77.2090, tz_name="Asia/Kolkata")


def test_case_file_sections_are_write_once():
    c = CaseFile(request={})
    c.put("a", "agent1", 1)
    with pytest.raises(SectionLocked):
        c.put("a", "agent2", 2)
    assert c.get("a") == 1 and c.authors == {"a": "agent1"}


def test_pipeline_runs_all_roles_and_labels_everything():
    r = run_pipeline(_birth(), query="Jupiter kendra Moon", forecast=("travel", "90d"),
                     today=date(2026, 12, 13))
    assert set(r["section_authors"].values()) >= {
        "astronomical_computation", "chart_construction", "sanskrit_research", "jyotisha_rules",
        "forecasting", "validation", "contradiction_auditor"}
    assert not any(k.startswith("_") for k in r["section_authors"])
    assert r["provenance"]["ephemeris"]["kernel_sha256"] and r["provenance"]["ayanamsha"] == "lahiri"
    assert r["forecast"]["kind"] == "prospective_forecast"
    assert r["validation"]["reproducible"] is True and r["narrative_provider"] == "template"
    assert r["citations"]["verification_summary"]["rules_with_verified_citation"] == 0
    assert "astronomical_fact" in r["statement_labels"]


def test_pipeline_refuses_forbidden_forecast_without_crashing():
    r = run_pipeline(_birth(), forecast=("divorce", "12m"), today=date(2026, 12, 13))
    assert "refused" in r["forecast"] and "not forecast" in r["forecast"]["refused"]


def test_synthesis_withholds_forecast_when_validation_blocks():
    case = CaseFile(request={})
    from rishidrishti.agents.orchestrator import (
        AstronomicalComputationAgent,
        ChartConstructionAgent,
    )
    AstronomicalComputationAgent().run(case, _birth())
    ChartConstructionAgent().run(case)
    case.put("forecast", "forecasting", {"confidence": "low", "kind": "x"})
    case.put("validation", "validation", {"blocking": True, "findings": []})
    rep = ChiefSynthesisAgent().run(case)
    assert rep["forecast"] is None and "blocking" in rep["forecast_withheld_reason"]


def test_synthesis_cannot_override_sections():
    case = CaseFile(request={})
    from rishidrishti.agents.orchestrator import (
        AstronomicalComputationAgent,
        ChartConstructionAgent,
    )
    AstronomicalComputationAgent().run(case, _birth())
    ChartConstructionAgent().run(case)
    before = json.dumps(case.get("chart_summary"), sort_keys=True)
    ChiefSynthesisAgent().run(case)
    assert json.dumps(case.get("chart_summary"), sort_keys=True) == before
    with pytest.raises(SectionLocked):
        case.put("chart_summary", "chief_synthesis", {})


# ------------------------------------------------------------------ API
def test_api_refuses_to_start_without_strong_key(store):
    for bad in (None, "", "short"):
        with pytest.raises(RuntimeError, match="API key"):
            create_app(bad, store)


def test_api_auth(client):
    assert client.get("/health").status_code == 200
    assert client.post("/v1/chart", json=BIRTH).status_code == 401
    assert client.post("/v1/chart", json=BIRTH, headers={"X-API-Key": "x" * 24}).status_code == 401
    assert client.post("/v1/chart", json=BIRTH, headers=H).status_code == 200


def test_api_chart_values(client):
    j = client.post("/v1/chart", json={**BIRTH, "local_datetime": "2000-01-01T12:00:00",
                                       "tz_name": None, "utc_offset_hours": 0}, headers=H).json()
    assert j["planets"]["sun"]["position"]["rashi_index"] == 8
    assert j["provenance"]["ayanamsha_value_deg"] == pytest.approx(23.853, abs=0.01)
    assert len(j["mahadashas"]) == 9


def test_api_validation_errors_are_422_without_stack_traces(client):
    for bad in ({**BIRTH, "latitude": 95}, {**BIRTH, "tz_name": "Not/AZone"}, {**BIRTH, "tz_name": None},
                {**BIRTH, "local_datetime": "2024-03-10T02:30:00", "tz_name": "America/New_York"}):
        r = client.post("/v1/chart", json=bad, headers=H)
        assert r.status_code == 422, bad
        assert "Traceback" not in r.text


def test_api_sweep_and_scripture_and_time(client):
    s = client.post("/v1/chart/sweep", json={**BIRTH, "plus_minus_minutes": 10, "step_minutes": 5}, headers=H)
    assert s.status_code == 200 and s.json()["n_samples"] == 5
    assert client.post("/v1/chart/sweep", json={**BIRTH, "plus_minus_minutes": 9999}, headers=H).status_code == 422
    r = client.get("/v1/scripture/search", params={"q": "Jupiter Moon kendra"}, headers=H).json()
    assert r["results"] and r["results"][0]["citations"][0]["locator"] is None
    assert client.get("/v1/scripture/search", params={"q": "Jupiter", "verified_only": True},
                      headers=H).json()["results"] == []
    t = client.get("/v1/time", params={"local": "2000-01-01T17:30:00", "tz_name": "Asia/Kolkata"}, headers=H)
    assert t.status_code == 200 and t.json()["utc_iso"].startswith("2000-01-01T12:00:00")


def test_api_analyze_and_forbidden_forecast(client):
    ok = client.post("/v1/analyze", headers=H, json={
        "birth": BIRTH, "forecast_category": "property", "forecast_period": "6m", "today": "2026-12-13"})
    assert ok.status_code == 200 and ok.json()["forecast"]["kind"] == "prospective_forecast"
    bad = client.post("/v1/analyze", headers=H, json={
        "birth": BIRTH, "forecast_category": "death", "forecast_period": "12m", "today": "2026-12-13"})
    assert bad.status_code == 200 and "refused" in bad.json()["forecast"]


def test_api_profile_lifecycle_consent_and_erasure(client, store):
    body = {"label": "me", "birth": BIRTH, "consent": False}
    assert client.post("/v1/profiles", json=body, headers=H).status_code == 403
    body["consent"] = True
    pid = client.post("/v1/profiles", json=body, headers=H).json()["id"]
    assert client.post(f"/v1/profiles/{pid}/events", headers=H,
                       json={"category": "travel", "start": "2019-03-01", "description": "trip"}).status_code == 201
    assert client.get(f"/v1/profiles/{pid}/events", headers=H).json()[0]["description"] == "trip"
    assert client.delete(f"/v1/profiles/{pid}", headers=H).status_code == 204
    assert client.get(f"/v1/profiles/{pid}/events", headers=H).json() == []
    assert client.delete(f"/v1/profiles/{pid}", headers=H).status_code == 404
    assert client.post("/v1/profiles/nope/events", headers=H,
                       json={"category": "travel", "start": "2019-03-01", "description": "x"}).status_code == 404


def test_rate_limiter():
    t = [0.0]
    rl = RateLimiter(3, 10.0, clock=lambda: t[0])
    for _ in range(3):
        rl.check("k")
    with pytest.raises(Exception, match="429|rate"):
        rl.check("k")
    t[0] = 11.0
    rl.check("k")  # window slid
    rl.check("other")  # independent key


def test_api_rate_limit_end_to_end(store):
    c = TestClient(create_app(KEY, store, rate_limit=3))
    codes = [c.get("/v1/ephemeris/info", headers=H).status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]


def test_forecast_payloads_in_log_hold_no_personal_data(store):
    from rishidrishti.chart.builder import build_chart
    from rishidrishti.forecast.engine import make_forecast, register_forecast
    ch = build_chart(datetime(1990, 6, 15, 12), 28.6139, 77.2090, tz_name="Asia/Kolkata")
    log = RecordLog(clock=lambda: datetime(2026, 12, 13, tzinfo=UTC))
    register_forecast(log, make_forecast(ch, "travel", "90d", date(2026, 12, 13), sample_every_days=21))
    blob = json.dumps(log.entries[0].payload)
    assert "Kolkata" not in blob and "28.6139" not in blob and "1990-06-15" not in blob


# ------------------------------------------------------------------ thread safety
def test_store_is_safe_under_concurrent_threads():
    import threading

    s = Store(":memory:", key=generate_key())
    pid = s.create_profile("c", {"a": 1}, consent=True, actor="t")
    errors: list[Exception] = []

    def work(i):
        try:
            for j in range(25):
                s.add_event(pid, "travel", date(2020, 1, 1) + timedelta(days=j), f"e{i}-{j}", actor=f"w{i}")
                s.get_birth(pid, f"w{i}")
        except Exception as e:  # noqa: BLE001 - collect any failure from any thread
            errors.append(e)

    threads = [threading.Thread(target=work, args=(i,)) for i in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert errors == []
    assert len(s.list_events(pid, "t")) == 8 * 25
    assert len(s.audit_entries()) == 1 + 8 * 25 * 2 + 1  # create + (add+read)*200 + list
