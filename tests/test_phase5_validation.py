import math
from datetime import UTC, date, datetime

import pytest

from rishidrishti.analysis.events import RecordKind, RecordLog
from rishidrishti.chart.builder import build_chart
from rishidrishti.forecast.engine import make_forecast, register_forecast
from rishidrishti.knowledge.models import Citation
from rishidrishti.rules.engine import load_seed_registry, run_rules
from rishidrishti.validation import stats
from rishidrishti.validation.auditor import audit_forecast, audit_rule_report, has_blocking
from rishidrishti.validation.lab import (
    TestSplitGuard,
    run_lab,
    sample_control_dates,
    split_by_person,
)
from rishidrishti.validation.lab import (
    test_hypothesis as run_hypothesis,
)
from rishidrishti.validation.scoring import record_outcome, score_log
from rishidrishti.validation.synthetic import make_person


# ------------------------------------------------------------------ multiple comparisons
def test_holm_textbook_example():
    # p = .01, .04, .03, .005 with alpha .05, m=4: sorted .005(<=.0125 Y) .01(<=.0167 Y) .03(<=.025 N) stop
    assert stats.holm_bonferroni([0.01, 0.04, 0.03, 0.005]) == [True, False, False, True]


def test_bh_textbook_example():
    # sorted: .005 (<=.0125), .01 (<=.025), .03 (<=.0375 Y), .04 (<=.05 Y) => all four rejected at q=.05
    assert stats.benjamini_hochberg([0.01, 0.04, 0.03, 0.005]) == [True, True, True, True]
    assert stats.benjamini_hochberg([0.2, 0.5, 0.9]) == [False, False, False]


def test_holm_is_never_less_strict_than_unadjusted_but_never_more_liberal_than_bh():
    ps = [0.001, 0.008, 0.02, 0.04, 0.2, 0.5]
    holm, bh = stats.holm_bonferroni(ps), stats.benjamini_hochberg(ps)
    assert all(b or not h for h, b in zip(holm, bh, strict=True))  # Holm rejections subset of BH
    assert sum(holm) <= sum(p < 0.05 for p in ps)


def test_correction_edge_cases():
    assert stats.holm_bonferroni([]) == [] and stats.benjamini_hochberg([]) == []
    assert stats.holm_bonferroni([0.04]) == [True]


# ------------------------------------------------------------------ exact binomial
def test_binomial_sf_known_values():
    assert stats.binomial_sf(0, 10, 0.3) == 1.0
    assert stats.binomial_sf(11, 10, 0.3) == 0.0
    assert stats.binomial_sf(10, 10, 0.5) == pytest.approx(1 / 1024)
    assert stats.binomial_sf(8, 10, 0.5) == pytest.approx((45 + 10 + 1) / 1024)
    assert stats.binomial_sf(1, 5, 0.2) == pytest.approx(1 - 0.8 ** 5)


def test_clopper_pearson_known_values():
    lo, hi = stats.clopper_pearson(0, 10)
    assert lo == 0.0 and hi == pytest.approx(0.3085, abs=1e-3)  # 1 - 0.025**(1/10)
    lo, hi = stats.clopper_pearson(5, 10)
    assert (lo, hi) == (pytest.approx(0.1871, abs=2e-3), pytest.approx(0.8129, abs=2e-3))
    assert stats.clopper_pearson(10, 10)[1] == 1.0
    assert stats.clopper_pearson(0, 0) == (0.0, 1.0)


def test_minimum_detectable_effect_monotone_in_n():
    small = stats.minimum_detectable_effect_binomial(10, 0.3)
    large = stats.minimum_detectable_effect_binomial(100, 0.3)
    assert small is None or large < small
    assert large is not None and 0.3 < large < 0.6


# ------------------------------------------------------------------ scoring rules
def test_brier_and_logloss_known_values():
    assert stats.brier_score([1.0, 0.0], [1, 0]) == 0.0
    assert stats.brier_score([0.5, 0.5], [1, 0]) == 0.25
    assert stats.log_loss([0.5, 0.5], [1, 0]) == pytest.approx(math.log(2))
    assert stats.log_loss([1.0], [0]) > 30  # clipped, finite
    with pytest.raises(ValueError):
        stats.brier_score([1.2], [1])
    with pytest.raises(ValueError):
        stats.brier_score([0.5], [1, 0])


def test_brier_skill_against_base_rate():
    out = [1, 0, 0, 0]
    assert stats.brier_skill_vs_base_rate([0.25] * 4, out, 0.25) == pytest.approx(0.0)  # = reference
    assert stats.brier_skill_vs_base_rate([0.9, 0.1, 0.1, 0.1], out, 0.25) > 0.5
    assert stats.brier_skill_vs_base_rate([0.1, 0.9, 0.9, 0.9], out, 0.25) < 0


def test_calibration_bins():
    probs = [0.1, 0.1, 0.9, 0.9]
    bins = stats.calibration_bins(probs, [0, 0, 1, 1], n_bins=5)
    assert bins == [(0.1, 0.0, 2), (0.9, 1.0, 2)]


def test_permutation_pvalue_detects_and_ignores():
    a, b = [5, 6, 7, 8, 9] * 3, [1, 2, 3, 4, 5] * 6
    _, p_real = stats.permutation_pvalue(stats.mean_diff, a, b, n_perm=2000, seed=1)
    assert p_real < 0.01
    _, p_same = stats.permutation_pvalue(stats.mean_diff, [1, 2, 3, 4, 5] * 3, [1, 2, 3, 4, 5] * 6,
                                         n_perm=2000, seed=1)
    assert p_same > 0.3
    assert stats.permutation_pvalue(stats.mean_diff, a, b, 500, 5) == stats.permutation_pvalue(
        stats.mean_diff, a, b, 500, 5)  # deterministic given seed


def test_permutation_pvalue_is_never_zero():
    # Totally separated groups: no shuffle can match the observed difference except the identity,
    # which is counted via the +1 correction. A valid permutation p-value is >= 1/(1+n_perm).
    _, p = stats.permutation_pvalue(stats.mean_diff, [100] * 5, [0] * 30, n_perm=999, seed=2)
    assert p == pytest.approx(1 / 1000) and p > 0.0
    _, p_none = stats.permutation_pvalue(stats.mean_diff, [0] * 5, [100] * 30, n_perm=999, seed=2)
    assert p_none == pytest.approx(1.0)


# ------------------------------------------------------------------ validator calibration
def test_control_sampling_respects_buffers_and_is_deterministic():
    evs = [date(2015, 1, 1), date(2016, 6, 1)]
    c1 = sample_control_dates(date(2014, 1, 1), date(2017, 1, 1), evs, 50, 30, seed=3)
    assert c1 == sample_control_dates(date(2014, 1, 1), date(2017, 1, 1), evs, 50, 30, seed=3)
    assert all(abs((d - e).days) > 30 for d in c1 for e in evs)
    with pytest.raises(ValueError):
        sample_control_dates(date(2014, 1, 1), date(2014, 1, 5), [date(2014, 1, 3)], 10, 30, 0)


def test_validator_needs_enough_events():
    p = make_person("x", "travel", 2, seed=1)
    with pytest.raises(ValueError, match=">= 3"):
        run_hypothesis(p, "travel")


def test_validator_finds_nothing_on_null_people():
    people = [make_person(f"n{i}", "employment_change", 10, seed=300 + i) for i in range(10)]
    rep = run_lab(people, n_controls=50, n_perm=500, seed=11)
    assert rep.n_hypotheses_tested == 10
    assert rep.n_significant_holm == 0  # family-wise error control on pure noise
    assert rep.n_below_p05_uncorrected <= 3
    assert "do not outperform" in rep.verdict
    assert rep.expected_below_p05_by_chance == pytest.approx(0.5)


def test_validator_detects_planted_effect():
    people = [make_person(f"p{i}", "employment_change", 12, seed=700 + i, planted_strength=0.85)
              for i in range(5)]
    rep = run_lab(people, n_controls=60, n_perm=800, seed=13)
    assert rep.n_significant_holm >= 4
    assert all(r.observed_diff > 0 for r in rep.results)
    assert "not causation" in rep.verdict


def test_lab_skips_other_and_sparse_categories():
    p = make_person("a", "travel", 5, seed=2)
    assert run_lab([p], categories=["other", "travel", "property"], n_controls=30, n_perm=200).n_hypotheses_tested == 1


# ------------------------------------------------------------------ splitting / leakage
def test_split_is_person_level_disjoint_and_deterministic():
    ids = [f"p{i}" for i in range(20)]
    s = split_by_person(ids, 0.5, 0.25, seed=4)
    assert s == split_by_person(ids, 0.5, 0.25, seed=4)
    all_ids = s["train"] + s["validation"] + s["test"]
    assert sorted(all_ids) == sorted(ids) and len(set(all_ids)) == 20
    assert (len(s["train"]), len(s["validation"]), len(s["test"])) == (10, 5, 5)
    with pytest.raises(ValueError):
        split_by_person(["a", "a"])
    with pytest.raises(ValueError):
        split_by_person(ids, 0.8, 0.3)


def test_test_split_is_single_use_and_requires_frozen_indicators(monkeypatch):
    g = TestSplitGuard(["a", "b"])
    with pytest.raises(RuntimeError, match="freeze"):
        g.evaluate(lambda ids: ids)
    g.freeze()
    assert g.evaluate(lambda ids: len(ids)) == 2
    with pytest.raises(RuntimeError, match="second look"):
        g.evaluate(lambda ids: ids)
    g2 = TestSplitGuard(["a"])
    g2.freeze()
    monkeypatch.setattr("rishidrishti.analysis.indicators.INDICATOR_SET_VERSION", "9.9")
    with pytest.raises(RuntimeError, match="contaminated"):
        g2.evaluate(lambda ids: ids)


# ------------------------------------------------------------------ outcome scoring
def _forecast_log(tmp_path):
    chart = build_chart(datetime(1990, 6, 15, 12), 28.6139, 77.2090, tz_name="Asia/Kolkata")
    log = RecordLog(tmp_path / "l.jsonl", clock=lambda: datetime(2026, 12, 13, 8, tzinfo=UTC))
    f = make_forecast(chart, "travel", "90d", date(2026, 12, 13), sample_every_days=14)
    return log, register_forecast(log, f), f


def test_outcome_rules(tmp_path):
    log, h, _f = _forecast_log(tmp_path)
    cid = log.entries[0].payload["claims"][0]["claim_id"]
    after = date(2027, 5, 1)
    with pytest.raises(ValueError, match="before its window"):
        record_outcome(log, h, cid, True, "x", date(2027, 1, 1))
    with pytest.raises(ValueError, match="evidence"):
        record_outcome(log, h, cid, True, " ", after)
    with pytest.raises(ValueError, match="logged forecast"):
        record_outcome(log, "0" * 64, cid, True, "x", after)
    with pytest.raises(ValueError, match="unknown claim"):
        record_outcome(log, h, "nope", True, "x", after)
    log._clock = lambda: datetime(2027, 5, 1, tzinfo=UTC)
    record_outcome(log, h, cid, True, "boarding pass dated 2027-02-03", after)
    with pytest.raises(ValueError, match="already recorded"):
        record_outcome(log, h, cid, False, "changed my mind", after)
    assert log.entries[-1].kind is RecordKind.RETROSPECTIVE and log.entries[0].kind is RecordKind.FORECAST
    log.verify()


def test_score_log_reports_honest_verdicts(tmp_path):
    log = RecordLog(tmp_path / "l.jsonl", clock=lambda: datetime(2027, 6, 1, tzinfo=UTC))
    assert score_log(log, 0.5).verdict == "No resolved forecasts yet."
    for i, occurred in enumerate([True] * 8 + [False] * 2):
        log.append(RecordKind.RETROSPECTIVE, {"outcome_for": f"h{i}", "claim_id": "c", "occurred": occurred})
    s = score_log(log, base_rate=0.7)
    assert (s.n_resolved, s.n_hits) == (10, 8) and s.p_value_vs_base_rate == pytest.approx(0.3828, abs=1e-3)
    assert "not distinguishable" in s.verdict and s.minimum_detectable_hit_rate > 0.8
    assert "exceeds" in score_log(log, base_rate=0.3).verdict
    with pytest.raises(ValueError):
        score_log(log, 1.0)


# ------------------------------------------------------------------ auditor challenges
@pytest.fixture(scope="module")
def chart():
    return build_chart(datetime(1990, 6, 15, 12), 28.6139, 77.2090, tz_name="Asia/Kolkata")


def test_auditor_passes_clean_forecast_but_notes_untested(chart):
    f = make_forecast(chart, "property", "6m", date(2026, 12, 13), sample_every_days=21)
    found = audit_forecast(f, today=date(2026, 12, 13))
    assert not has_blocking(found) and any(x.code == "UNTESTED_INDICATORS" for x in found)


@pytest.mark.parametrize("field,value,code", [
    ("narrative", "There is a 70% probability this happens. Within this interpretive framework.", "INVENTED_PROBABILITY"),
    ("narrative", "Within this interpretive framework, this will certainly happen.", "CERTAINTY_LANGUAGE"),
    ("narrative", "Within this interpretive framework, a divorce is likely.", "FORBIDDEN_TOPIC"),
    ("narrative", "Something will happen.", "MISSING_CONDITIONAL_FRAMING"),
    ("observable_criteria", "", "NO_CRITERIA"),
    ("alternative_outcomes", [], "MISSING_SECTIONS"),
])
def test_auditor_challenges_tampered_forecasts(chart, field, value, code):
    f = make_forecast(chart, "property", "6m", date(2026, 12, 13), sample_every_days=21)
    bad = f.model_copy(update={field: value})
    assert code in {x.code for x in audit_forecast(bad, date(2026, 12, 13))}


def test_auditor_catches_retrospective_label_and_unsupported_confidence(chart):
    f = make_forecast(chart, "property", "6m", date(2026, 12, 13), sample_every_days=21)
    assert any(x.code == "RETROSPECTIVE_AS_FORECAST" and x.severity == "blocking"
               for x in audit_forecast(f, today=date(2026, 12, 20)))
    w = f.window.model_copy(update={"mean_score": 0.0, "baseline_mean_score": 2.0})
    assert any(x.code == "CONFIDENCE_NOT_SUPPORTED"
               for x in audit_forecast(f.model_copy(update={"confidence": "elevated", "window": w}),
                                       date(2026, 12, 13)))


def test_auditor_reports_rule_issues():
    reg = load_seed_registry()
    ch = build_chart(datetime(2000, 1, 1, 12), 28.6139, 77.2090, utc_offset_hours=0.0)
    found = audit_rule_report(run_rules(reg, ch), reg)
    codes = {x.code for x in found}
    assert "UNVERIFIED_CITATION" in codes and "UNTESTED_RULE" in codes and "EXCEPTION_TRIGGERED" in codes
    assert not has_blocking(found)
    assert Citation(source_id="x").verification.value == "unverified"
