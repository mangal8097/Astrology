"""Mode E: POST /v1/lab/run (research laboratory), plus the lab changes made for it."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from rishidrishti.api import app as app_mod
from rishidrishti.api.app import create_app
from rishidrishti.api.store import Store, generate_key
from rishidrishti.chart.builder import build_chart
from rishidrishti.validation import lab
from rishidrishti.validation.synthetic import make_person

KEY = "k" * 24
H = {"X-API-Key": KEY}


@pytest.fixture()
def client():
    return TestClient(create_app(KEY, Store(":memory:", key=generate_key())))


def _person_body(seed, n_events=6, pid="p1", category="employment_change"):
    """Return (request person dict, equivalent lab.Person) built from the SAME birth data."""
    p = make_person(pid, category, n_events, seed=seed)
    # make_person births: reconstruct the inputs it used so the API builds an identical chart.
    import random

    from rishidrishti.validation.synthetic import random_birth
    local, lat, lon = random_birth(random.Random(seed))
    birth = {"local_datetime": local.isoformat(), "latitude": lat, "longitude": lon, "utc_offset_hours": 5.5}
    body = {"pid": pid, "birth": birth, "window_start": p.window_start.isoformat(),
            "window_end": p.window_end.isoformat(),
            "events": [{"category": e.category, "start": e.start.isoformat(), "description": "x"}
                       for e in p.events]}
    return body, p


def test_requires_api_key(client):
    assert client.post("/v1/lab/run", json={}).status_code == 401
    assert client.post("/v1/lab/run", json={}, headers={"X-API-Key": "wrong" * 5}).status_code == 401


def test_endpoint_matches_direct_lab_call_exactly(client):
    """The endpoint must be a thin wrapper: same data in => identical numbers out."""
    body1, p1 = _person_body(11, pid="a")
    body2, p2 = _person_body(12, pid="b")
    req = {"persons": [body1, body2], "n_controls": 40, "n_perm": 300, "seed": 5}
    r = client.post("/v1/lab/run", json=req, headers=H)
    assert r.status_code == 200, r.text
    direct = lab.run_lab([p1, p2], None, n_controls=40, n_perm=300, seed=5, alpha=0.05)
    got = r.json()["report"]
    assert got["n_hypotheses_tested"] == direct.n_hypotheses_tested == 2
    for a, b in zip(got["results"], direct.results, strict=True):
        assert a["person_id"] == b.person_id and a["category"] == b.category
        assert a["p_value"] == pytest.approx(b.p_value, abs=0)
        assert a["observed_diff"] == pytest.approx(b.observed_diff, abs=1e-12)
    assert got["verdict"] == direct.verdict


def test_response_discloses_settings_and_carries_the_caveats(client):
    body, _ = _person_body(21)
    r = client.post("/v1/lab/run", json={"persons": [body], "n_controls": 30, "n_perm": 200}, headers=H).json()
    assert r["settings"]["n_controls"] == 30 and r["settings"]["dates_scored"] == 6 + 30
    assert r["report"]["indicator_set_version"] and "UNVERIFIED_CONVENTION" in " ".join(r["report"]["caveats"])
    assert "p-hacking" in r["note"] and "Nothing was stored" in r["note"]


def test_nothing_is_persisted_by_the_lab(client):
    store = Store(":memory:", key=generate_key())
    c = TestClient(create_app(KEY, store))
    body, _ = _person_body(31)
    assert c.post("/v1/lab/run", json={"persons": [body], "n_controls": 30, "n_perm": 200}, headers=H).status_code == 200
    assert store.db.execute("SELECT COUNT(*) FROM profiles").fetchone()[0] == 0
    assert store.db.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0
    assert store.log_entries() == []


def test_too_few_events_gives_an_honest_empty_result_not_an_error(client):
    body, _ = _person_body(41, n_events=2)
    r = client.post("/v1/lab/run", json={"persons": [body], "n_controls": 30, "n_perm": 200}, headers=H)
    assert r.status_code == 200
    assert r.json()["report"]["n_hypotheses_tested"] == 0
    assert "No testable hypotheses" in r.json()["report"]["verdict"]


# ------------------------------------------------------------------ input validation and limits
def test_event_outside_control_window_is_rejected(client):
    body, _ = _person_body(51)
    body["events"][0]["start"] = (date.fromisoformat(body["window_end"]) + timedelta(days=400)).isoformat()
    r = client.post("/v1/lab/run", json={"persons": [body], "n_controls": 30, "n_perm": 200}, headers=H)
    assert r.status_code == 422 and "outside the control window" in r.text


def test_lab_function_itself_rejects_events_outside_window():
    p = make_person("x", "travel", 5, seed=3)
    shifted = lab.Person(pid="x", chart=p.chart, events=p.events, window_start=p.window_start + timedelta(days=4000),
                         window_end=p.window_end + timedelta(days=9000))
    with pytest.raises(ValueError, match="outside the control window"):
        lab.test_hypothesis(shifted, "travel", n_controls=30, n_perm=200)


def test_bad_window_duplicate_ids_unknown_category_all_422(client):
    body, _ = _person_body(61)
    bad_window = {**body, "window_end": body["window_start"]}
    assert client.post("/v1/lab/run", json={"persons": [bad_window]}, headers=H).status_code == 422
    assert client.post("/v1/lab/run", json={"persons": [body, body]}, headers=H).status_code == 422
    bad_cat = {**body, "events": [{**body["events"][0], "category": "astrology_wins"}] + body["events"][1:]}
    assert client.post("/v1/lab/run", json={"persons": [bad_cat]}, headers=H).status_code == 422


@pytest.mark.parametrize("field,value", [("n_controls", 301), ("n_controls", 5), ("n_perm", 5001),
                                         ("n_perm", 10), ("alpha", 0.9), ("seed", -1)])
def test_parameter_bounds_enforced(client, field, value):
    body, _ = _person_body(71)
    r = client.post("/v1/lab/run", json={"persons": [body], field: value}, headers=H)
    assert r.status_code == 422


def test_too_many_persons_or_events_rejected(client):
    body, _ = _person_body(81)
    many = [{**body, "pid": f"p{i}"} for i in range(app_mod.LAB_MAX_PERSONS + 1)]
    assert client.post("/v1/lab/run", json={"persons": many}, headers=H).status_code == 422
    big = {**body, "events": body["events"] * 11}  # 66 > 60
    assert client.post("/v1/lab/run", json={"persons": [big]}, headers=H).status_code == 422


def test_cost_budget_refuses_before_doing_any_work(client, monkeypatch):
    """An oversized request must get 413 WITHOUT running the lab or building ten charts' worth of scoring."""
    called = []
    monkeypatch.setattr(app_mod.lab, "run_lab", lambda *a, **k: called.append(1))
    monkeypatch.setattr(app_mod, "LAB_MAX_SCORED_DATES", 100)
    body, _ = _person_body(91)
    r = client.post("/v1/lab/run", json={"persons": [body], "n_controls": 300}, headers=H)  # 6 + 300 > 100
    assert r.status_code == 413 and "limit is 100" in r.text
    assert called == []


def test_cost_estimator_mirrors_run_lab_selection_rule():
    p = make_person("x", "travel", 5, seed=4)
    few = make_person("y", "travel", 2, seed=5)  # below the 3-event minimum: skipped by run_lab
    assert lab.estimate_scored_dates([p, few], None, 40) == 5 + 40
    assert lab.estimate_scored_dates([p], ["education"], 40) == 0
    assert lab.estimate_scored_dates([p], ["travel"], 40) == 45


def test_stateless_between_requests_hypothesis_count_is_per_request(client):
    """Documented limitation, pinned: the count of hypotheses tried is NOT accumulated across calls."""
    body, _ = _person_body(101)
    req = {"persons": [body], "n_controls": 30, "n_perm": 200}
    a = client.post("/v1/lab/run", json=req, headers=H).json()["report"]["n_hypotheses_tested"]
    b = client.post("/v1/lab/run", json=req, headers=H).json()["report"]["n_hypotheses_tested"]
    assert a == b == 1


def test_chart_used_by_endpoint_equals_chart_built_directly():
    body, p = _person_body(111)
    from datetime import datetime
    b = body["birth"]
    c = build_chart(datetime.fromisoformat(b["local_datetime"]), b["latitude"], b["longitude"],
                    utc_offset_hours=b["utc_offset_hours"])
    assert c.lagna_rashi == p.chart.lagna_rashi


def test_categories_filter_restricts_what_is_tested_and_counted(client):
    """A person with two testable categories: the filter must change both the results and the
    number of hypotheses the multiple-testing correction is applied across."""
    a, _ = _person_body(121, n_events=5, category="travel")
    b, _ = _person_body(121, n_events=5, category="education")
    merged = {**a, "events": a["events"] + [{**e, "category": "education"} for e in b["events"]]}
    base = {"persons": [merged], "n_controls": 30, "n_perm": 200}
    both = client.post("/v1/lab/run", json=base, headers=H).json()["report"]
    only = client.post("/v1/lab/run", json={**base, "categories": ["travel"]}, headers=H).json()["report"]
    assert both["n_hypotheses_tested"] == 2 and only["n_hypotheses_tested"] == 1
    assert {r["category"] for r in both["results"]} == {"travel", "education"}
    assert {r["category"] for r in only["results"]} == {"travel"}
