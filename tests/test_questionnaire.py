import json
import random
import shutil
import subprocess
import tempfile
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from rishidrishti.analysis.events import FORBIDDEN_CLAIM_TERMS
from rishidrishti.chart.builder import build_chart
from rishidrishti.validation import questionnaire as Q
from rishidrishti.validation import stats
from rishidrishti.validation.questionnaire_html import render_html

TODAY = date(2026, 12, 13)
CATS = ["travel", "property"]


@pytest.fixture(scope="module")
def chart():
    return build_chart(datetime(1990, 6, 15, 12), 28.6139, 77.2090, tz_name="Asia/Kolkata")


@pytest.fixture(scope="module")
def built(chart):
    return Q.generate(chart, TODAY, CATS, seed=7)


def answers_from(key, rng, p_high, p_low, p_unsure=0.0):
    """Simulated respondent: P(correct) differs by arm. Repeats copy their original's answer."""
    a = {}
    for p in key.pairs:
        for item, pc in ((p.high_item, p_high), (p.low_item, p_low)):
            a[item] = "unsure" if rng.random() < p_unsure else ("correct" if rng.random() < pc else "not_correct")
    for rid, oid in key.repeats.items():
        a[rid] = a[oid]
    return a


# ------------------------------------------------------------------ design structure
def test_structure_and_matching(built):
    q, key, _ = built
    ids = [i.id for i in q.items]
    assert len(ids) == len(set(ids)) == 2 * len(key.pairs) + len(key.repeats)
    by_id = {i.id: i for i in q.items}
    for p in key.pairs:
        h, lo = by_id[p.high_item], by_id[p.low_item]
        assert h.category == lo.category == p.category and h.window_start != lo.window_start
        assert p.high_score > p.low_score and p.high_score - p.low_score >= 1.0  # min_gap enforced
        # matched pair = same block = within one block span of each other (block = 4 windows of 120 d)
        gap = abs((date.fromisoformat(h.window_start) - date.fromisoformat(lo.window_start)).days)
        assert gap <= 3 * 120
    first, last = date(2008, 6, 15), date(2026, 12, 13)
    for i in q.items:
        s, e = date.fromisoformat(i.window_start), date.fromisoformat(i.window_end)
        assert (e - s).days == 119 and first <= s and e <= last  # only adult life, never the future
    assert all(i.statement == Q.STATEMENTS[i.category] for i in q.items)  # identical form per category
    for oid in key.repeats.values():
        assert oid in ids


def test_high_arm_really_scores_higher_when_recomputed_independently(built, chart):
    """Recompute window scores from the public item dates alone; do not trust the key's stored scores."""
    from rishidrishti.validation.questionnaire import _window_score

    q, key, _ = built
    by_id = {i.id: i for i in q.items}

    def score(item):
        return _window_score(chart, item.category, date.fromisoformat(item.window_start),
                             date.fromisoformat(item.window_end), 5)

    for p in key.pairs:
        h, lo = score(by_id[p.high_item]), score(by_id[p.low_item])
        assert h == pytest.approx(p.high_score) and lo == pytest.approx(p.low_score)
        assert h - lo >= 1.0


def test_statements_avoid_forbidden_topics_and_are_checkable():
    for cat, text in Q.STATEMENTS.items():
        assert not FORBIDDEN_CLAIM_TERMS.search(text), cat
        assert "would show it" in text  # each names the kind of record that settles it


def test_deterministic_with_seed_and_random_without(chart):
    fixed = datetime(2026, 12, 13, tzinfo=UTC)
    a = Q.generate(chart, TODAY, ["travel"], seed=3, created_at=fixed)
    b = Q.generate(chart, TODAY, ["travel"], seed=3, created_at=fixed)
    assert a[0] == b[0] and a[1] == b[1]
    # created_at is the ONLY field that varies between same-seed runs; design and commitment do not
    c = Q.generate(chart, TODAY, ["travel"], seed=3)
    assert c[1] == a[1] and c[0].commitment == a[0].commitment and c[0].items == a[0].items
    assert Q.generate(chart, TODAY, ["travel"], seed=4)[0].commitment != a[0].commitment
    r1, r2 = (Q.generate(chart, TODAY, ["travel"])[1].seed for _ in range(2))
    assert r1 != r2  # without an explicit seed the design is not guessable


def test_input_validation(chart):
    for bad in ([], ["travel", "travel"], ["nonsense"]):
        with pytest.raises(ValueError):
            Q.generate(chart, TODAY, bad)
    with pytest.raises(ValueError, match="too short"):
        Q.generate(chart, date(2010, 1, 1), ["travel"])
    with pytest.raises(ValueError):
        Q.generate(chart, TODAY, ["travel"], window_days=10)


# ------------------------------------------------------------------ blinding (the property that matters)
def test_public_file_has_no_arm_information(built):
    q, key, _ = built
    assert set(q.model_dump()) == {"protocol_version", "questionnaire_id", "created_at",
                                   "indicator_set_version", "window_days", "items", "commitment",
                                   "instructions", "preregistration"}
    assert set(q.items[0].model_dump()) == {"id", "category", "window_start", "window_end", "statement"}
    blob = q.model_dump_json()
    # field names and values that would reveal the arms (not ordinary English like "matched pairs")
    for secret in ("high_score", "low_score", "high_item", "low_item", '"pairs"', '"repeats"', '"salt"',
                   key.salt):
        assert secret not in blob
    # No item-level field carries a number other than its dates: scores can only leak there.
    for it in q.items:
        assert set(it.model_dump()) == {"id", "category", "window_start", "window_end", "statement"}


def test_real_random_seed_is_not_recoverable_from_public_file(chart):
    q, key, _ = Q.generate(chart, TODAY, ["travel"])  # no explicit seed: 64 random bits
    assert key.seed > 2**32 and str(key.seed) not in q.model_dump_json()
    # ids are opaque: no id is a substring/derivation of arm membership
    assert all(len(i.id) == 9 and i.id[0] == "i" for i in q.items)


def test_question_order_is_not_correlated_with_arm(chart):
    high_first = total = 0
    for s in range(10):
        q, key, _ = Q.generate(chart, TODAY, ["travel"], seed=100 + s)
        pos = {it.id: n for n, it in enumerate(q.items)}
        for p in key.pairs:
            total += 1
            high_first += pos[p.high_item] < pos[p.low_item]
    # exact two-sided test against 50%: must NOT be extreme (would indicate order leaks the arm)
    p_two = 2 * min(stats.binomial_sf(high_first, total, 0.5), stats.binomial_sf(total - high_first, total, 0.5))
    assert total >= 25 and p_two > 0.01, (high_first, total, p_two)


def test_pair_members_and_repeats_are_separated(built):
    q, key, _ = built
    pos = {it.id: n for n, it in enumerate(q.items)}
    sep = min(5, max(1, len(q.items) // 4))
    for p in key.pairs:
        assert abs(pos[p.high_item] - pos[p.low_item]) >= sep
    for rid, oid in key.repeats.items():
        assert abs(pos[rid] - pos[oid]) >= sep


# ------------------------------------------------------------------ pre-registration commitment
def test_commitment_detects_altered_design(built):
    q, key, _ = built
    Q.verify_commitment(q, key)
    swapped = key.pairs[0].model_copy(update={"high_item": key.pairs[0].low_item,
                                              "low_item": key.pairs[0].high_item})
    tampered = key.model_copy(update={"pairs": [swapped, *key.pairs[1:]]})
    with pytest.raises(ValueError, match="commitment"):
        Q.verify_commitment(q, tampered)


def test_seal_and_open_key(built):
    _, key, _ = built
    blob, reveal = Q.seal_key(key)
    assert b"high_item" not in blob and key.pairs[0].high_item.encode() not in blob
    assert Q.open_key(blob, reveal) == key
    with pytest.raises(ValueError, match="cannot open"):
        Q.open_key(blob, Q.Fernet.generate_key().decode())


# ------------------------------------------------------------------ analysis: hand-computed
def resp(q, a):
    return Q.Responses(questionnaire_id=q.questionnaire_id, answers=a)


def test_all_pairs_favour_chart_gives_exact_sign_p(built):
    q, key, _ = built
    a = {}
    for p in key.pairs:
        a[p.high_item], a[p.low_item] = "correct", "not_correct"
    for rid, oid in key.repeats.items():
        a[rid] = a[oid]
    r = Q.analyse([(q, key, resp(q, a))])
    n = len(key.pairs)
    assert (r.primary.favour_chart, r.primary.against_chart, r.primary.discordant) == (n, 0, n)
    assert r.primary.p_one_sided == pytest.approx(0.5 ** n) and r.primary.significant
    assert r.repeat_consistency == 1.0 and "significant" in r.verdict and "replication" in r.verdict


def test_reverse_pattern_is_not_significant_and_two_sided_sees_it(built):
    q, key, _ = built
    a = {}
    for p in key.pairs:
        a[p.high_item], a[p.low_item] = "not_correct", "correct"
    r = Q.analyse([(q, key, resp(q, a))])
    assert r.primary.favour_chart == 0 and r.primary.p_one_sided == 1.0 and not r.primary.significant
    assert r.primary.p_two_sided == pytest.approx(2 * 0.5 ** len(key.pairs))  # reverse effect is visible


def test_unsure_and_concordant_pairs_are_excluded(built):
    q, key, _ = built
    a = {}
    for k, p in enumerate(key.pairs):
        if k == 0:
            a[p.high_item], a[p.low_item] = "correct", "not_correct"  # 1 favouring
        elif k == 1:
            a[p.high_item], a[p.low_item] = "not_correct", "correct"  # 1 against
        elif k == 2:
            a[p.high_item], a[p.low_item] = "correct", "correct"  # concordant
        elif k == 3:
            a[p.high_item], a[p.low_item] = "not_correct", "not_correct"  # concordant
        else:
            a[p.high_item], a[p.low_item] = "unsure", "correct"  # unusable
    r = Q.analyse([(q, key, resp(q, a))])
    assert (r.primary.favour_chart, r.primary.against_chart, r.primary.discordant) == (1, 1, 2)
    assert r.pairs_asked == len(key.pairs) and r.pairs_usable == 4
    assert "No conclusion possible" in r.verdict
    assert any("Fewer than 60%" in f for f in r.flags)


def test_repeat_consistency_flag(built):
    q, key, _ = built
    a = {}
    for p in key.pairs:
        a[p.high_item], a[p.low_item] = "correct", "not_correct"
    for k, (rid, oid) in enumerate(key.repeats.items()):
        a[rid] = a[oid] if k == 0 else ("not_correct" if a[oid] == "correct" else "correct")
    r = Q.analyse([(q, key, resp(q, a))])
    assert r.repeat_consistency == pytest.approx(1 / len(key.repeats))
    assert any("unreliable" in f for f in r.flags)


def test_unsure_imbalance_flag(built):
    q, key, _ = built
    a = {}
    for p in key.pairs:
        a[p.high_item], a[p.low_item] = "unsure", "correct"
    r = Q.analyse([(q, key, resp(q, a))])
    assert r.unsure_rate_high_windows == 1.0 and r.unsure_rate_low_windows == 0.0
    assert any("differ by arm" in f for f in r.flags)


def test_uninformative_statement_flag(built):
    q, key, _ = built
    a = {i.id: "not_correct" for i in q.items}  # nothing ever happened, in any window
    r = Q.analyse([(q, key, resp(q, a))])
    assert r.share_correct_overall == 0.0 and r.primary.discordant == 0
    assert any("barely discriminate" in f for f in r.flags)


def test_analysis_rejects_mismatched_inputs(built, chart):
    q, key, _ = built
    other_q, other_key, _ = Q.generate(chart, TODAY, ["travel"], seed=99)
    with pytest.raises(ValueError, match="commitment"):
        Q.analyse([(q, other_key, resp(q, {}))])
    with pytest.raises(ValueError, match="mismatch"):
        Q.analyse([(q, key, Q.Responses(questionnaire_id="Qother", answers={}))])
    with pytest.raises(ValueError, match="not in the questionnaire"):
        Q.analyse([(q, key, resp(q, {"nope": "correct"}))])
    with pytest.raises(ValueError, match="nothing"):
        Q.analyse([])
    assert other_q.questionnaire_id != q.questionnaire_id


def test_pooling_two_people_adds_pairs(built, chart):
    q1, k1, _ = built
    q2, k2, _ = Q.generate(chart, TODAY, CATS, seed=8)

    def fav(k):
        a = {}
        for p in k.pairs:
            a[p.high_item], a[p.low_item] = "correct", "not_correct"
        return a

    r = Q.analyse([(q1, k1, resp(q1, fav(k1))), (q2, k2, resp(q2, fav(k2)))])
    assert r.n_questionnaires == 2 and r.primary.discordant == len(k1.pairs) + len(k2.pairs)


# ------------------------------------------------------------------ analysis: calibration by simulation
def test_critical_values():
    assert Q.critical_k(4) is None  # 4 of 4 gives p=0.0625: can never reach 0.05
    assert Q.critical_k(5) == 5
    assert Q.critical_k(10) == 9 and Q.critical_k(20) == 15 and Q.critical_k(0) is None
    assert Q.sign_p(0, 0) == 1.0 and Q.sign_p(7, 10) == pytest.approx(176 / 1024)


def test_false_positive_rate_under_the_null(built):
    """Respondent whose answers ignore the chart: the primary test must fire <= ~5% of the time."""
    q, key, _ = built
    rng = random.Random(1)
    hits = n = 0
    for _ in range(600):
        a = answers_from(key, rng, 0.35, 0.35, p_unsure=0.1)
        r = Q.analyse([(q, key, resp(q, a))])
        hits += r.primary.significant
        n += 1
    assert hits / n <= 0.06, hits / n  # exact test is conservative; never above nominal


def exact_power(n_pairs, ph, pl):
    """Exact power of the primary test by enumerating (favour, against) counts - no simulation."""
    from math import comb
    b, c = ph * (1 - pl), (1 - ph) * pl
    rest = 1 - b - c
    return sum(comb(n_pairs, B) * comb(n_pairs - B, C) * b ** B * c ** C * rest ** (n_pairs - B - C)
               for B in range(n_pairs + 1) for C in range(n_pairs - B + 1)
               if B + C > 0 and Q.sign_p(B, B + C) <= 0.05)


def test_power_matches_exact_calculation_and_shows_the_honest_limit(built):
    q, key, _ = built
    n = len(key.pairs)
    rng = random.Random(2)
    reps = 400
    for ph, pl in ((0.85, 0.15), (0.45, 0.35)):
        sim = sum(Q.analyse([(q, key, resp(q, answers_from(key, rng, ph, pl)))]).primary.significant
                  for _ in range(reps)) / reps
        exact = exact_power(n, ph, pl)
        assert abs(sim - exact) < 0.06, (ph, pl, sim, exact)  # simulation agrees with the maths
    assert exact_power(n, 0.85, 0.15) > 0.75  # only a very large effect is reliably found
    assert exact_power(n, 0.45, 0.35) < 0.10  # one person cannot find a modest one
    assert exact_power(40, 0.6, 0.4) < 0.5  # even 40 pairs would not reliably find 60% vs 40%


def test_pooling_people_raises_power_for_a_modest_effect(chart):
    designs = [Q.generate(chart, TODAY, CATS, seed=500 + s) for s in range(6)]
    rng = random.Random(3)
    hits = 0
    for _ in range(80):
        sets = [(q, k, resp(q, answers_from(k, rng, 0.6, 0.4))) for q, k, _ in designs]
        hits += Q.analyse(sets).primary.significant
    assert hits / 80 > 0.5  # six people detect what one cannot


# ------------------------------------------------------------------ HTML form
def test_html_embeds_only_public_data(built):
    q, key, _ = built
    html = render_html(q)
    for secret in ("high_score", "low_score", "high_item", "low_item", key.salt):
        assert secret not in html
    assert q.questionnaire_id in html and all(i.id in html for i in q.items)
    assert "innerHTML" not in html and "http://" not in html and "https://" not in html  # offline, no tracking


def test_html_is_script_safe(built):
    q, _, _ = built
    hostile = q.model_copy(update={"items": [q.items[0].model_copy(update={"statement": "x</script><b>y"})]})
    html = render_html(hostile)
    assert "</script><b>" not in html and "\\u003c/script" in html


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_html_form_runs_end_to_end_under_node(built):
    q, _, _ = built
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as d:
        page = Path(d) / "q.html"
        page.write_text(render_html(q), encoding="utf-8")
        res = subprocess.run(["node", str(root / "scripts" / "check_questionnaire_ui.mjs"), str(page)],
                             capture_output=True, text=True, timeout=60, check=False)
    assert res.returncode == 0, res.stderr + res.stdout
    out = json.loads(res.stdout.strip().splitlines()[-1])
    assert out["button_disabled_before_complete"] is True and out["button_enabled_when_complete"] is True
    assert out["exported_questionnaire_id"] == q.questionnaire_id and out["exported_n"] == len(q.items)


# ------------------------------------------------------------------ CLI workflow end to end
def test_cli_make_then_analyse_roundtrip(tmp_path, capsys):
    from rishidrishti.validation import questionnaire_cli as C

    out = tmp_path / "q1"
    rc = C.main(["make", "--birth", "1990-06-15T12:00", "--lat", "28.6139", "--lon", "77.2090",
                 "--tz", "Asia/Kolkata", "--categories", "travel", "property", "--today", "2026-12-13",
                 "--out", str(out)])
    assert rc == 0
    files = {p.name for p in out.iterdir()}
    assert files == {"questionnaire.html", "questionnaire.json", "key.sealed", "reveal.key.txt", "COMMITMENT.txt"}
    # privacy: no birth details written anywhere
    for p in out.iterdir():
        text = p.read_bytes()
        for needle in (b"1990-06-15", b"28.6139", b"77.2090", b"Kolkata"):
            assert needle not in text, (p.name, needle)
    q = Q.Questionnaire.model_validate_json((out / "questionnaire.json").read_text())
    assert (out / "COMMITMENT.txt").read_text().strip() == q.commitment
    reveal = (out / "reveal.key.txt").read_text().strip()
    key = Q.open_key((out / "key.sealed").read_bytes(), reveal)
    answers = {}
    for p in key.pairs:
        answers[p.high_item], answers[p.low_item] = "correct", "not_correct"
    for rid, oid in key.repeats.items():
        answers[rid] = answers[oid]
    (out / "responses.json").write_text(json.dumps({"questionnaire_id": q.questionnaire_id, "answers": answers}))
    capsys.readouterr()
    assert C.main(["analyse", "--sets", str(out), "--reveal", reveal]) == 0
    printed = capsys.readouterr().out
    assert "VERDICT" in printed and f'"discordant": {len(key.pairs)}' in printed
    # refuses to overwrite, and refuses a mismatched number of reveal keys
    assert C.main(["make", "--birth", "1990-06-15T12:00", "--lat", "28.6", "--lon", "77.2", "--tz", "Asia/Kolkata",
                   "--categories", "travel", "--out", str(out)]) == 2
    assert C.main(["analyse", "--sets", str(out), "--reveal", reveal, reveal]) == 2
    with pytest.raises(ValueError, match="cannot open"):
        C.main(["analyse", "--sets", str(out), "--reveal", Q.Fernet.generate_key().decode()])
