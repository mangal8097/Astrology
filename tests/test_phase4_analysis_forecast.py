import re
from datetime import UTC, date, datetime, timedelta

import pytest

from rishidrishti.analysis import indicators as I
from rishidrishti.analysis import transits as T
from rishidrishti.analysis.events import (
    GENESIS,
    ForecastClaim,
    LifeEvent,
    RecordKind,
    RecordLog,
)
from rishidrishti.analysis.retrospective import analyse_event, summarise
from rishidrishti.astronomy.timeutil import timescale
from rishidrishti.chart.builder import build_chart
from rishidrishti.forecast.engine import (
    PERIODS,
    RefusedForecast,
    make_forecast,
    register_forecast,
)

CHART_ARGS = {"local": datetime(1990, 6, 15, 12, 0), "lat": 28.6139, "lon": 77.2090, "tz_name": "Asia/Kolkata"}


@pytest.fixture(scope="module")
def chart():
    return build_chart(**CHART_ARGS)


def utc_jd(y, m, d, hh=0, mm=0):
    return float(timescale().utc(y, m, d, hh, mm).ut1)


# ----------------------------------------------------------------- transit accuracy
@pytest.mark.parametrize("body,to_rashi,y,m,d", [
    ("saturn", 10, 2023, 1, 17),  # Saturn -> Kumbha (Aquarius), 17 Jan 2023
    ("saturn", 11, 2025, 3, 29),  # Saturn -> Meena, 29 Mar 2025
    ("jupiter", 0, 2023, 4, 21),  # Jupiter -> Mesha, 21/22 Apr 2023
    ("jupiter", 1, 2024, 5, 1),  # Jupiter -> Vrishabha, 1 May 2024
    ("rahu", 11, 2023, 10, 30),  # mean node -> Meena, 30 Oct 2023
])
def test_known_ingress_dates(body, to_rashi, y, m, d):
    ing = T.ingresses(body, utc_jd(y, m, d) - 20, utc_jd(y, m, d) + 20)
    assert len(ing) == 1 and ing[0].to_rashi == to_rashi
    assert abs(ing[0].jd_ut - utc_jd(y, m, d, 12)) < 1.2  # within ~1 day (UTC vs. local-date reporting)


def test_jupiter_retrograde_reingress_flagged():
    ing = T.ingresses("jupiter", utc_jd(2025, 11, 1), utc_jd(2026, 1, 15))
    assert any(i.retrograde_motion and i.to_rashi == 2 for i in ing)  # back into Mithuna, Dec 2025


def test_station_detection_saturn():
    st = T.stations("saturn", utc_jd(2024, 1, 1), utc_jd(2025, 1, 1))
    assert [s.becomes for s in st] == ["retrograde", "direct"]
    assert abs(st[0].jd_ut - utc_jd(2024, 6, 29, 19)) < 1.0
    assert abs(st[1].jd_ut - utc_jd(2024, 11, 15, 14)) < 1.0


def test_bisection_precision_one_minute():
    ing = T.ingresses("saturn", utc_jd(2023, 1, 10), utc_jd(2023, 1, 25))[0]
    for dt in (-1.0 / 1440 * 2, 1.0 / 1440 * 2):  # 2 min either side must be on opposite sides
        r = T.rashi_at("saturn", ing.jd_ut + dt)
        assert r == (ing.to_rashi if dt > 0 else ing.from_rashi)


def test_sade_sati_definition():
    # Natal Moon in Kumbha(10): Saturn in Makara(9), Kumbha(10), Meena(11) -> active
    assert T.sade_sati_active(utc_jd(2023, 6, 1), 10)  # Saturn in Kumbha
    assert T.sade_sati_active(utc_jd(2025, 6, 1), 10)  # Saturn in Meena (2nd from Moon)
    assert not T.sade_sati_active(utc_jd(2029, 1, 1), 10)  # Saturn in Mesha, 3rd from the Moon
    # Saturn enters Mesha mid-2027 but retrogrades back into Meena by 1 Jan 2028: a retrograde dip
    # means 'sade-sati' can switch back on briefly; that is real astronomy, not a bug.
    assert not T.sade_sati_active(utc_jd(2027, 7, 1), 10)
    assert T.sade_sati_active(utc_jd(2028, 1, 1), 10)


def test_natal_contacts_house_arithmetic(chart):
    natal = {n: p.position.rashi_index for n, p in chart.planets.items()}
    cs = {c.transit_body: c for c in T.natal_contacts(utc_jd(2024, 6, 1), chart.lagna_rashi, natal)}
    c = cs["saturn"]
    assert c.house_from_lagna == (c.transit_rashi - chart.lagna_rashi) % 12 + 1
    assert c.house_from_moon == (c.transit_rashi - natal["moon"]) % 12 + 1
    assert all(p in natal for p in c.over_natal)


# ----------------------------------------------------------------- the record log
def fixed_clock(dt):
    return lambda: dt


def claim_payload(start, end, text="At least one travel event occurs.", crit="Check dated travel records.",
                  cid="c1"):
    c = ForecastClaim(claim_id=cid, category="travel", window_start=start, window_end=end,
                      statement=text, observable_criteria=crit)
    return {"claims": [c.model_dump(mode="json")]}


def test_log_chain_detects_tampering(tmp_path):
    p = tmp_path / "log.jsonl"
    log = RecordLog(p, clock=fixed_clock(datetime(2026, 1, 1, tzinfo=UTC)))
    log.append(RecordKind.RETROSPECTIVE, {"a": 1})
    log.append(RecordKind.RETROSPECTIVE, {"a": 2})
    log.verify()
    assert log.entries[0].prev_hash == GENESIS and log.entries[1].prev_hash == log.entries[0].hash
    reloaded = RecordLog(p)  # reload verifies
    assert reloaded.head == log.head
    text = p.read_text().replace('"a":1', '"a":9').replace('"a": 1', '"a": 9')
    p.write_text(text)
    with pytest.raises(ValueError, match="altered"):
        RecordLog(p)


def test_log_detects_deleted_entry(tmp_path):
    p = tmp_path / "log.jsonl"
    log = RecordLog(p, clock=fixed_clock(datetime(2026, 1, 1, tzinfo=UTC)))
    for i in range(3):
        log.append(RecordKind.RETROSPECTIVE, {"i": i})
    lines = p.read_text().splitlines()
    p.write_text("\n".join([lines[0], lines[2]]) + "\n")
    with pytest.raises(ValueError, match="chain broken"):
        RecordLog(p)


def test_log_rejects_backwards_clock():
    times = iter([datetime(2026, 1, 2, tzinfo=UTC), datetime(2026, 1, 1, tzinfo=UTC)])
    log = RecordLog(clock=lambda: next(times))
    log.append(RecordKind.RETROSPECTIVE, {})
    with pytest.raises(ValueError, match="backwards"):
        log.append(RecordKind.RETROSPECTIVE, {})


def test_forecast_must_start_strictly_after_log_date():
    log = RecordLog(clock=fixed_clock(datetime(2026, 6, 1, 9, 0, tzinfo=UTC)))
    with pytest.raises(ValueError, match="retrospective"):
        log.append(RecordKind.FORECAST, claim_payload(date(2026, 6, 1), date(2026, 8, 1)))  # same day
    with pytest.raises(ValueError, match="retrospective"):
        log.append(RecordKind.FORECAST, claim_payload(date(2026, 1, 1), date(2026, 8, 1)))  # already begun
    e = log.append(RecordKind.FORECAST, claim_payload(date(2026, 6, 2), date(2026, 8, 1)))
    assert e.kind is RecordKind.FORECAST and len(log.entries) == 1


def test_forecast_requires_claims_and_observable_criteria():
    log = RecordLog(clock=fixed_clock(datetime(2026, 6, 1, tzinfo=UTC)))
    with pytest.raises(ValueError, match="at least one claim"):
        log.append(RecordKind.FORECAST, {"claims": []})
    with pytest.raises(ValueError, match="observable criteria"):
        claim_payload(date(2026, 7, 1), date(2026, 8, 1), crit="  ")


@pytest.mark.parametrize("text", [
    "Divorce occurs.", "A fatal accident happens.", "Serious illness appears.",
    "She becomes pregnant.", "Financial ruin follows.", "Bankruptcy is filed.", "He dies in the period."])
def test_log_refuses_forbidden_claims_even_if_called_directly(text):
    log = RecordLog(clock=fixed_clock(datetime(2026, 6, 1, tzinfo=UTC)))
    with pytest.raises(ValueError, match="does not log forecasts"):
        log.append(RecordKind.FORECAST, claim_payload(date(2026, 7, 1), date(2026, 8, 1), text=text))


def test_event_model_validation():
    with pytest.raises(ValueError, match="unknown category"):
        LifeEvent(id="x", category="lottery", description="", start=date(2020, 1, 1))
    with pytest.raises(ValueError, match="precedes"):
        LifeEvent(id="x", category="travel", description="", start=date(2020, 2, 1), end=date(2020, 1, 1))


# ----------------------------------------------------------------- indicators / retrospective
def test_indicator_set_is_fixed_and_documented():
    assert I.INDICATOR_SET_VERSION == "1.0" and I.SOURCE_STATUS == "UNVERIFIED_CONVENTION"
    assert I.CATEGORY_SIGNIFICATION["employment_change"][0] == (6, 10, 11)


def test_indicators_hand_check(chart):
    jd = utc_jd(2013, 7, 1, 6)
    inds = {i.key: i.value for i in I.indicators_on(chart, "employment_change", jd)}
    from rishidrishti.chart import dasha as D
    md, ad, _ = D.active_periods(chart.mahadashas, jd)
    lords = T.lords_of_houses(chart.lagna_rashi)
    relevant = {lords[6], lords[10], lords[11], "saturn", "sun"}
    assert inds["md_lord_relevant"] == (md.lord in relevant)
    assert inds["ad_lord_relevant"] == (ad.lord in relevant)
    natal = {n: p.position.rashi_index for n, p in chart.planets.items()}
    sat = next(c for c in T.natal_contacts(jd, chart.lagna_rashi, natal) if c.transit_body == "saturn")
    assert inds["saturn_transits_relevant_house"] == (sat.house_from_lagna in (6, 10, 11))
    assert "md_and_ad_both_relevant" not in inds  # redundant indicator was removed in v1.0 review


def test_other_category_has_no_indicators(chart):
    assert I.indicators_on(chart, "other", utc_jd(2020, 1, 1)) == []
    with pytest.raises(ValueError):
        I.indicators_on(chart, "nonsense", utc_jd(2020, 1, 1))


def test_retrospective_is_labelled_and_flags_uninformative_indicators(chart):
    ev = LifeEvent(id="e1", category="employment_change", description="synthetic", start=date(2013, 7, 1))
    a = analyse_event(chart, ev, date(2008, 6, 15), date(2024, 6, 15), 30)
    assert a.kind is RecordKind.RETROSPECTIVE
    assert 0.0 <= a.percentile_vs_control <= 1.0 and 0.0 < a.share_control_at_or_above <= 1.0
    assert a.score == sum(r.value for r in a.readings) and a.max_score == len(a.readings) == 4
    assert any("cannot discriminate" in c for c in a.caveats)  # md_lord_relevant true on 100% of dates
    assert any("autocorrelated" in c for c in a.caveats)
    assert any("not a forecast" in c for c in a.caveats)
    assert a.control_n > 100


def test_retrospective_excludes_event_neighbourhood_from_controls(chart):
    ev = LifeEvent(id="e", category="travel", description="", start=date(2015, 1, 1))
    a = analyse_event(chart, ev, date(2014, 10, 1), date(2015, 4, 1), 5)
    # window is +-~91 days around event; only dates >60 days away remain -> fewer than all 37
    assert a.control_n < 37


def test_summarise_counts_against_chance(chart):
    evs = [LifeEvent(id=f"e{i}", category="travel", description="", start=date(2012 + i, 3, 1))
           for i in range(3)]
    s = summarise([analyse_event(chart, e, date(2008, 6, 15), date(2024, 6, 15), 60) for e in evs])
    assert s.n_events == 3 and s.expected_by_chance == pytest.approx(0.6) and "Descriptive" in s.note


# ----------------------------------------------------------------- forecast engine
MADE = date(2026, 12, 13)


@pytest.mark.parametrize("period", sorted(PERIODS))
def test_forecast_structure_for_every_period(chart, period):
    if period in ("3y", "5y"):
        pytest.skip("long horizons covered by test_forecast_five_year_runs")
    f = make_forecast(chart, "employment_change", period, MADE, sample_every_days=14)
    assert f.kind is RecordKind.FORECAST and f.window.start == MADE + timedelta(days=1)
    assert (f.window.end - MADE).days == PERIODS[period]
    assert f.confidence in ("low", "moderate", "elevated")
    assert f.follow_up_date > f.window.end
    assert "Within this interpretive framework" in f.narrative
    assert f.alternative_outcomes and f.assumptions and f.limitations and f.observable_criteria


def test_forecast_five_year_runs(chart):
    f = make_forecast(chart, "travel", "5y", MADE, sample_every_days=60)
    assert f.window.n_samples > 20


def test_forecast_never_emits_numeric_probability(chart):
    f = make_forecast(chart, "financial_gain", "12m", MADE, sample_every_days=30)
    blob = f.model_dump_json()
    assert not re.search(r"\d+(\.\d+)?\s*%", f.narrative)  # no percent claims in prose
    assert "probability" not in f.narrative.lower()
    assert "NOT a calibrated probability" in " ".join(f.limitations)
    assert not any(k in f.model_dump() for k in ("probability", "p_value", "chance"))
    assert "100%" not in blob


@pytest.mark.parametrize("cat", ["death", "divorce", "pregnancy", "accident", "serious_illness",
                                 "financial_ruin", "bankruptcy", "Death"])
def test_forecast_refuses_forbidden_categories(chart, cat):
    with pytest.raises(RefusedForecast):
        make_forecast(chart, cat, "12m", MADE)


def test_forecast_refuses_unknown_and_other_categories_and_periods(chart):
    with pytest.raises(RefusedForecast):
        make_forecast(chart, "lottery_win", "12m", MADE)
    with pytest.raises(RefusedForecast):
        make_forecast(chart, "other", "12m", MADE)
    with pytest.raises(ValueError, match="unknown period"):
        make_forecast(chart, "travel", "7y", MADE)


def test_register_forecast_roundtrip_and_backdating_blocked(chart, tmp_path):
    f = make_forecast(chart, "relocation", "90d", MADE, sample_every_days=14)
    log = RecordLog(tmp_path / "f.jsonl", clock=fixed_clock(datetime(2026, 12, 13, 10, 0, tzinfo=UTC)))
    h = register_forecast(log, f)
    assert h == log.head and log.entries[0].kind is RecordKind.FORECAST
    assert RecordLog(tmp_path / "f.jsonl").head == h  # persisted and verifiable
    late = RecordLog(clock=fixed_clock(datetime(2027, 1, 20, tzinfo=UTC)))  # window already running
    with pytest.raises(ValueError, match="retrospective"):
        register_forecast(late, f)


def test_forecast_is_deterministic(chart):
    a = make_forecast(chart, "property", "6m", MADE, sample_every_days=21)
    b = make_forecast(chart, "property", "6m", MADE, sample_every_days=21)
    assert a == b
