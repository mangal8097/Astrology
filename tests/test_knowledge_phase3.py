import json
from datetime import datetime

import pytest
from pydantic import ValidationError

from rishidrishti.chart.builder import build_chart
from rishidrishti.knowledge.models import Citation, Edition, Source, Verification
from rishidrishti.knowledge.registry import Registry, RegistryError
from rishidrishti.rules import schema as S
from rishidrishti.rules.engine import load_seed_registry, run_rules
from rishidrishti.rules.evaluator import ChartFacts, evaluate, evaluate_rule

ARIES, TAURUS, GEMINI, CANCER, LEO, VIRGO, LIBRA, SCORPIO, SAG, CAPRI, AQUA, PISCES = range(12)


def facts(rashi, lagna=ARIES, dignity=None, retro=None, combust=None, dasha=None):
    planets = ("sun", "moon", "mars", "mercury", "jupiter", "venus", "saturn", "rahu", "ketu")
    full = {p: rashi.get(p, (rashi.get("moon", 0) + 5) % 12) for p in planets}
    return ChartFacts(
        lagna_rashi=lagna, rashi=full,
        dignity={p: (dignity or {}).get(p, "in_neutral_sign") for p in planets},
        retrograde={p: (retro or {}).get(p, False) for p in planets},
        combust={p: (combust or {}).get(p, False) for p in planets},
        active_dasha=dasha or {})


# ------------------------------------------------------------------ integrity invariants
def test_text_without_locator_rejected():
    for field in ("sanskrit", "transliteration", "literal_translation", "interpretive_translation"):
        with pytest.raises(ValidationError, match="locator"):
            Citation(source_id="x", **{field: "some text"})


def test_verified_citation_needs_locator_and_text():
    with pytest.raises(ValidationError):
        Citation(source_id="x", verification=Verification.VERIFIED)
    with pytest.raises(ValidationError):
        Citation(source_id="x", locator="1.1", verification=Verification.VERIFIED)
    ok = Citation(source_id="x", locator="1.1", literal_translation="t", verification=Verification.VERIFIED)
    assert ok.has_text


def test_verified_source_needs_edition():
    base = {"id": "s", "title": "T", "literature_type": "horoscopic", "attributed_author": "A",
                "attribution_note": "uncertain"}
    with pytest.raises(ValidationError, match="edition"):
        Source(**base, verification="verified")
    Source(**base, verification="verified",
           edition=Edition(translator_or_editor="E", publisher="P", year=1990))


def _src(verified: bool) -> Source:
    kw = {"edition": Edition(translator_or_editor="E", publisher="P", year=1990)} if verified else {}
    return Source(id="s", title="T", literature_type="horoscopic", attributed_author=None,
                  attribution_note="n", verification="verified" if verified else "unverified", **kw)


def _rule(rid="r1", cites=None, contradicts=None, cond=None, domain="d", valence="neutral"):
    return S.Rule(
        id=rid, name=rid, domain=domain, school="general",
        preconditions=cond or S.PlanetInRashi(planet="sun", rashis=[0]),
        interpretation="x", valence=valence, contradicts=contradicts or [],
        citations=cites if cites is not None else [Citation(source_id="s")])


def test_registry_rejects_verified_citation_on_unverified_source():
    reg = Registry()
    reg.add_source(_src(verified=False))
    bad = Citation(source_id="s", locator="1.1", literal_translation="t", verification=Verification.VERIFIED)
    with pytest.raises(RegistryError, match="unverified source"):
        reg.add_rule(_rule(cites=[bad]))


def test_registry_rejects_unknown_source_duplicate_and_missing_citation():
    reg = Registry()
    reg.add_source(_src(False))
    with pytest.raises(RegistryError, match="unknown source"):
        reg.add_rule(_rule(cites=[Citation(source_id="nope")]))
    with pytest.raises(RegistryError, match="no citation"):
        reg.add_rule(_rule(cites=[]))
    reg.add_rule(_rule())
    with pytest.raises(RegistryError, match="duplicate rule"):
        reg.add_rule(_rule())
    with pytest.raises(RegistryError, match="duplicate source"):
        reg.add_source(_src(False))


def test_registry_unknown_conflict_reference():
    reg = Registry()
    reg.add_source(_src(False))
    reg.add_rule(_rule(contradicts=["ghost"]))
    with pytest.raises(RegistryError, match="unknown rule"):
        reg.validate_conflicts()


def test_seed_data_makes_no_verified_claims_and_contains_no_scripture_text():
    reg = load_seed_registry()
    summary = reg.verification_summary()
    assert summary["rules"] >= 4
    assert summary["rules_with_verified_citation"] == 0 and summary["sources_verified"] == 0
    for r in reg.rules.values():
        for c in r.citations:
            assert not c.has_text  # nothing quoted, ever
            assert c.verification is Verification.UNVERIFIED
            if c.locator is None:
                assert c.attribution_confidence == "none"
            else:  # a locator is allowed only as an unchecked pointer into the OCR'd BPHS text
                assert c.source_id == "bphs_ocr_unverified_edition" and "OCR" in c.locator
                assert c.attribution_confidence in ("none", "low")
        assert all(s.verification is Verification.UNVERIFIED and s.edition is None
                   for s in reg.sources.values())
        assert r.evidence_status is S.EvidenceStatus.UNTESTED
        assert r.confidence == "not_assessed"
        assert "within this interpretive framework" in r.interpretation.lower()  # conditional wording
    assert reg.validate_conflicts() is None


def test_seed_json_roundtrips_through_models(tmp_path):
    reg = load_seed_registry()
    dumped = {"sources": [s.model_dump(mode="json") for s in reg.sources.values()],
              "rules": [r.model_dump(mode="json") for r in reg.rules.values()]}
    p = tmp_path / "x.json"
    p.write_text(json.dumps(dumped))
    reg2 = Registry()
    reg2.load_json(p)
    assert reg2.rules.keys() == reg.rules.keys()


# ------------------------------------------------------------------ condition semantics
def test_planet_in_house_relative_to_lagna_and_planet():
    f = facts({"moon": LEO, "jupiter": SCORPIO}, lagna=LEO)
    assert evaluate(S.PlanetInHouse(planet="moon", houses=[1]), f).result
    assert evaluate(S.PlanetInHouse(planet="jupiter", houses=[1, 4, 7, 10], relative_to="moon"), f).result  # 4th
    assert not evaluate(S.PlanetInHouse(planet="jupiter", houses=[5], relative_to="moon"), f).result


def test_lord_of_house():
    f = facts({"moon": LEO, "mars": SCORPIO, "venus": TAURUS}, lagna=ARIES)  # lord of 1st = Mars
    t = evaluate(S.LordOfHouseInHouses(house=1, in_houses=[8]), f)
    assert t.result and "mars" in t.detail
    assert not evaluate(S.LordOfHouseInHouses(house=1, in_houses=[1]), f).result
    # lord of 2nd (Taurus) = Venus, in Taurus => house 2
    assert evaluate(S.LordOfHouseInHouses(house=2, in_houses=[2]), f).result


def test_dignity_retrograde_combust_conjunction():
    f = facts({"sun": LEO, "mercury": LEO}, dignity={"sun": "own_sign"}, retro={"saturn": True},
              combust={"mercury": True})
    assert evaluate(S.PlanetDignity(planet="sun", dignities=["own_sign", "exalted"]), f).result
    assert evaluate(S.Retrograde(planet="saturn"), f).result
    assert evaluate(S.Combust(planet="mercury"), f).result
    assert evaluate(S.Conjunction(planets=["sun", "mercury"]), f).result
    assert not evaluate(S.Conjunction(planets=["sun", "saturn"]), f).result


def test_no_planets_in_houses_excludes_and_ignores_moon_itself():
    f = facts({"moon": ARIES, "sun": TAURUS, "mars": CANCER, "rahu": PISCES})
    cond = S.NoPlanetsInHouses(relative_to="moon", houses=[2, 12], exclude=["sun", "rahu", "ketu"])
    assert evaluate(cond, f).result  # sun(2nd) & rahu(12th) excluded; nobody else there
    f2 = facts({"moon": ARIES, "mercury": TAURUS})
    assert not evaluate(cond, f2).result


def test_boolean_combinators_and_three_valued_logic():
    f = facts({"moon": ARIES})  # no dasha supplied
    dl = S.DashaLord(level="mahadasha", planets=["saturn"])
    assert evaluate(dl, f).result is None
    true_c = S.PlanetInHouse(planet="moon", houses=[1])
    false_c = S.PlanetInHouse(planet="moon", houses=[2])
    assert evaluate(S.All(conditions=[true_c, dl]), f).result is None
    assert evaluate(S.All(conditions=[false_c, dl]), f).result is False  # False dominates
    assert evaluate(S.Any(conditions=[true_c, dl]), f).result is True  # True dominates
    assert evaluate(S.Any(conditions=[false_c, dl]), f).result is None
    assert evaluate(S.Not(condition=dl), f).result is None
    assert evaluate(S.Not(condition=false_c), f).result is True


def test_dasha_condition_with_dasha_supplied():
    f = facts({"moon": ARIES}, dasha={"mahadasha": "saturn", "antardasha": "venus"})
    assert evaluate(S.DashaLord(level="mahadasha", planets=["saturn"]), f).result
    assert not evaluate(S.DashaLord(level="antardasha", planets=["saturn"]), f).result


def test_unknown_planet_raises():
    with pytest.raises(ValueError, match="unknown planet"):
        evaluate(S.PlanetInRashi(planet="pluto", rashis=[0]), facts({}))


def test_trace_tree_exposes_every_subcondition():
    f = facts({"moon": ARIES})
    c = S.All(conditions=[S.PlanetInHouse(planet="moon", houses=[1]),
                          S.Any(conditions=[S.Retrograde(planet="saturn"), S.Combust(planet="sun")])])
    t = evaluate(c, f)
    assert len(t.children) == 2 and len(t.children[1].children) == 2
    assert t.result is False  # Any: nothing true -> False; All -> False


def test_condition_json_roundtrip_discriminated_union():
    r = _rule(cond=S.All(conditions=[S.Not(condition=S.Retrograde(planet="saturn")),
                                     S.PlanetInRashi(planet="sun", rashis=[0])]))
    again = S.Rule.model_validate_json(r.model_dump_json())
    assert again == r


# ------------------------------------------------------------------ rule semantics (hand-built)
def test_gaja_kesari_fires_and_exception_reported():
    reg = load_seed_registry()
    rule = reg.rules["yoga.gaja_kesari.v1"]
    f = facts({"moon": ARIES, "jupiter": CANCER})  # 4th from Moon
    r = evaluate_rule(rule, f)
    assert r.fired and not r.triggered_exceptions
    f2 = facts({"moon": ARIES, "jupiter": CANCER}, dignity={"jupiter": "debilitated"})
    r2 = evaluate_rule(rule, f2)
    assert r2.fired and r2.triggered_exceptions  # still reported, with the exception attached
    f3 = facts({"moon": ARIES, "jupiter": TAURUS})  # 2nd from Moon
    assert evaluate_rule(rule, f3).fired is False


def test_kemadruma_and_its_cancellation():
    reg = load_seed_registry()
    rule = reg.rules["yoga.kemadruma.v1"]
    f = facts({"moon": ARIES, "sun": TAURUS, "mars": LEO, "mercury": LEO, "jupiter": LEO,
               "venus": LEO, "saturn": LEO}, lagna=LEO)
    # Mars/Mercury/Jupiter/Venus/Saturn in Leo = lagna (kendra) -> cancellation trigger
    r = evaluate_rule(rule, f)
    assert r.fired and r.triggered_exceptions


def _facts_w(rashi, waxing=True, **kw):
    f = facts(rashi, **kw)
    f.moon_waxing = waxing
    return f


# ---- BPHS-definition rules (hand-built charts; every case derived from the OCR'd text, unverified)
def test_benefic_influence_conjunct_or_aspected():
    jup_cancer = {"moon": ARIES, "jupiter": CANCER}
    # Venus conjunct Jupiter -> influenced
    assert evaluate(S.BeneficInfluence(planet="jupiter"), _facts_w({**jup_cancer, "venus": CANCER})).result
    # Venus 7th from Jupiter (Capricorn) -> aspected
    assert evaluate(S.BeneficInfluence(planet="jupiter"), _facts_w({**jup_cancer, "venus": CAPRI})).result
    # Only the Sun (malefic) conjunct -> not benefic influence; put all others far away
    far = {"venus": VIRGO, "mercury": VIRGO, "saturn": VIRGO, "mars": VIRGO}
    r = evaluate(S.BeneficInfluence(planet="jupiter"), _facts_w({**jup_cancer, **far, "sun": CANCER}, waxing=False))
    assert r.result is False


def test_benefic_status_of_moon_and_mercury():
    # waxing Moon conjunct Jupiter counts; waning Moon does not (nothing else benefic nearby)
    base = {"jupiter": CANCER, "moon": CANCER, "venus": VIRGO, "mercury": VIRGO, "sun": VIRGO,
            "mars": VIRGO, "saturn": VIRGO}
    assert evaluate(S.BeneficInfluence(planet="jupiter"), _facts_w(base, waxing=True)).result
    assert evaluate(S.BeneficInfluence(planet="jupiter"), _facts_w(base, waxing=False)).result is False
    # Mercury with Saturn is malefic: Mercury conjunct Jupiter alone does not count
    m = {"jupiter": CANCER, "mercury": CANCER, "saturn": CANCER, "moon": VIRGO, "venus": VIRGO,
         "sun": VIRGO, "mars": VIRGO}
    assert evaluate(S.BeneficInfluence(planet="jupiter"), _facts_w(m, waxing=False)).result is False
    m2 = {**m, "saturn": VIRGO}  # Mercury now unafflicted -> benefic
    assert evaluate(S.BeneficInfluence(planet="jupiter"), _facts_w(m2, waxing=False)).result


def test_benefic_influence_undecidable_only_when_moon_phase_matters():
    base = {"jupiter": CANCER, "moon": CANCER, "venus": VIRGO, "mercury": VIRGO, "sun": VIRGO,
            "mars": VIRGO, "saturn": VIRGO}
    f = _facts_w(base)
    f.moon_waxing = None
    assert evaluate(S.BeneficInfluence(planet="jupiter"), f).result is None
    f2 = _facts_w({**base, "venus": CANCER})
    f2.moon_waxing = None  # Venus already qualifies in both phases
    assert evaluate(S.BeneficInfluence(planet="jupiter"), f2).result is True


def _gk(rashi, **kw):
    rule = load_seed_registry().rules["yoga.gaja_kesari_bphs.v1"]
    return evaluate_rule(rule, _facts_w(rashi, **kw)).fired


def test_gaja_kesari_bphs_requires_every_clause():
    ok = {"moon": ARIES, "jupiter": CANCER, "venus": CANCER}  # 4th from Moon, benefic Venus with it
    assert _gk(ok, lagna=ARIES) is True
    # kendra from the LAGNA (not the Moon) also qualifies: Jupiter 2nd from Moon, but 4th from lagna Aries
    assert _gk({"moon": LEO, "jupiter": CANCER, "venus": CANCER}, lagna=ARIES) is True
    # not in any kendra: Jupiter Taurus is 2nd from both Moon and lagna Aries... lagna Aries -> 2nd
    assert _gk({"moon": ARIES, "jupiter": TAURUS, "venus": TAURUS}, lagna=ARIES) is False
    # no benefic influence (waning Moon far away, Venus/Mercury far, sun/mars/saturn elsewhere)
    far = {"moon": ARIES, "jupiter": CANCER, "venus": VIRGO, "mercury": VIRGO}
    assert _gk(far, lagna=ARIES, waxing=False) is False
    # debilitated / combust / enemy-sign each independently remove the yoga
    assert _gk(ok, dignity={"jupiter": "debilitated"}) is False
    assert _gk(ok, combust={"jupiter": True}) is False
    assert _gk(ok, dignity={"jupiter": "in_enemy_sign"}) is False
    assert _gk(ok, dignity={"jupiter": "in_great_enemy_sign"}) is False
    assert _gk(ok, dignity={"jupiter": "in_friend_sign"}) is True


def test_bphs_gaja_kesari_is_stricter_than_popular_version():
    reg = load_seed_registry()
    popular, bphs = reg.rules["yoga.gaja_kesari.v1"], reg.rules["yoga.gaja_kesari_bphs.v1"]
    # debilitated Jupiter in a kendra from the Moon: popular fires (with exception), BPHS does not
    f = _facts_w({"moon": ARIES, "jupiter": CANCER, "venus": CANCER}, dignity={"jupiter": "debilitated"})
    assert evaluate_rule(popular, f).fired and not evaluate_rule(bphs, f).fired


def _km(rashi, lagna=ARIES):
    rule = load_seed_registry().rules["yoga.kemadruma_bphs.v1"]
    return evaluate_rule(rule, _facts_w(rashi, lagna=lagna)).fired


def _isolated(**over):
    """Moon in Gemini (lagna Aries: Moon is in the 3rd, not a kendra); every graha placed in a sign that is
    NOT in houses 1/2/12 from the Moon and not a kendra from the lagna, unless overridden."""
    base = {p: SAG for p in ("sun", "mars", "mercury", "jupiter", "venus", "saturn", "rahu", "ketu")}
    # SAG = 9th from Aries lagna (not kendra); from Gemini Moon it is the 7th (not 1/2/12)
    return {"moon": GEMINI, **base, **over}


def test_kemadruma_bphs_each_clause():
    assert _km(_isolated()) is True
    assert _km(_isolated(sun=CANCER)) is True  # Sun excluded everywhere
    assert _km(_isolated(mars=GEMINI)) is False  # with the Moon
    assert _km(_isolated(mars=TAURUS)) is False  # 12th from Moon
    assert _km(_isolated(mars=CANCER)) is False  # 2nd from Moon
    assert _km(_isolated(saturn=ARIES)) is False  # kendra from lagna (1st), not near Moon
    assert _km(_isolated(venus=LIBRA)) is False  # 7th from lagna Aries
    assert _km(_isolated(mercury=CAPRI)) is False  # 10th from lagna Aries
    assert _km(_isolated(rahu=CANCER)) is False  # nodes count as occupants (only the Sun is excluded)


def test_kemadruma_moon_in_kendra_does_not_count_as_its_own_kendra_occupant():
    # Moon in Aries = lagna kendra itself; with no other graha anywhere near, the yoga is still formed
    assert _km({"moon": ARIES, **{p: SAG for p in ("sun", "mars", "mercury", "jupiter", "venus", "saturn",
                                                   "rahu", "ketu")}}) is True


def test_bphs_and_popular_kemadruma_disagree_where_documented():
    reg = load_seed_registry()
    popular, bphs = reg.rules["yoga.kemadruma.v1"], reg.rules["yoga.kemadruma_bphs.v1"]
    # Jupiter in lagna (kendra): popular fires but is 'cancelled'; BPHS says the yoga does not form
    f = _facts_w(_isolated(jupiter=ARIES))
    rp, rb = evaluate_rule(popular, f), evaluate_rule(bphs, f)
    assert rp.fired and rp.triggered_exceptions and rb.fired is False
    # Rahu in the 2nd from the Moon: popular ignores nodes (fires); BPHS counts it (does not fire)
    f2 = _facts_w(_isolated(rahu=CANCER))
    assert evaluate_rule(popular, f2).fired and evaluate_rule(bphs, f2).fired is False


def test_seed_sourcing_status_is_honest():
    reg = load_seed_registry()
    cited = {rid: [c.locator for c in r.citations] for rid, r in reg.rules.items()}
    assert all("OCR" in loc for loc in cited["yoga.kemadruma_bphs.v1"] + cited["yoga.gaja_kesari_bphs.v1"]
               + cited["yoga.hamsa.v1"])
    assert cited["yoga.budha_aditya.v1"] == [None]  # nothing found; stays unsourced
    assert cited["yoga.kemadruma.v1"] == [None] and cited["yoga.gaja_kesari.v1"] == [None]
    assert "NOT the BPHS definition" in reg.rules["yoga.kemadruma.v1"].name


def test_real_chart_sets_moon_phase_and_new_rules_are_decidable():
    ch = build_chart(**CHART)
    f = ChartFacts.from_chart(ch)
    assert isinstance(f.moon_waxing, bool)
    rep = run_rules(load_seed_registry(), ch)
    assert "yoga.kemadruma_bphs.v1" not in rep.undecidable and "yoga.gaja_kesari_bphs.v1" not in rep.undecidable


def test_hamsa_requires_both_dignity_and_kendra():
    rule = load_seed_registry().rules["yoga.hamsa.v1"]
    assert evaluate_rule(rule, facts({"jupiter": SAG}, lagna=ARIES, dignity={"jupiter": "own_sign"})).fired is False  # 9th house
    assert evaluate_rule(rule, facts({"jupiter": CANCER}, lagna=ARIES, dignity={"jupiter": "exalted"})).fired  # 4th


# ------------------------------------------------------------------ engine on real charts
CHART = {"local": datetime(1990, 6, 15, 12, 0), "lat": 28.6139, "lon": 77.2090, "tz_name": "Asia/Kolkata"}


def test_engine_partitions_every_rule_exactly_once():
    reg = load_seed_registry()
    rep = run_rules(reg, build_chart(**CHART))
    ids = [r.rule_id for r in rep.fired] + rep.not_fired + rep.undecidable
    assert sorted(ids) == sorted(reg.rules) and len(ids) == len(set(ids))
    assert set(rep.unverified_sources_in_fired) <= {"secondary_unspecified", "bphs_ocr_unverified_edition"}
    assert bool(rep.unverified_sources_in_fired) == bool(rep.fired)  # every seed rule is unverified
    assert "not a prediction" in rep.disclaimer


def test_engine_reports_declared_and_valence_conflicts():
    reg = Registry()
    reg.add_source(_src(False))
    always = S.PlanetInRashi(planet="sun", rashis=list(range(12)))
    reg.add_rule(_rule("a", cond=always, contradicts=["b"], domain="career", valence="traditionally_favourable"))
    reg.add_rule(_rule("b", cond=always, domain="career", valence="traditionally_unfavourable"))
    reg.add_rule(_rule("c", cond=always, domain="family", valence="traditionally_unfavourable"))
    rep = run_rules(reg, build_chart(**CHART))
    kinds = {(c.kind, c.rule_ids) for c in rep.conflicts}
    assert ("declared", ("a", "b")) in kinds
    assert ("opposing_valence_same_domain", ("a", "b")) not in kinds  # same pair not double-reported
    assert not any("c" in c.rule_ids for c in rep.conflicts)  # different domain, undeclared


def test_engine_undecidable_without_dasha_then_decidable_with_it():
    reg = Registry()
    reg.add_source(_src(False))
    reg.add_rule(_rule("d", cond=S.DashaLord(level="mahadasha", planets=["rahu", "jupiter", "saturn", "mercury",
                                                                   "ketu", "venus", "sun", "moon", "mars"])))
    ch = build_chart(**CHART)
    assert run_rules(reg, ch).undecidable == ["d"]
    rep = run_rules(reg, ch, at_jd=ch.provenance.time.jd_ut + 10)
    assert [r.rule_id for r in rep.fired] == ["d"]


# ------------------------------------------------------------------ retrieval
def test_search_ranks_relevant_rule_and_never_invents():
    reg = load_seed_registry()
    hits = reg.search("Jupiter kendra from the Moon reputation")
    assert hits and hits[0][0].id == "yoga.gaja_kesari.v1"
    assert all(r.id in reg.rules for r, _ in hits)
    assert reg.search("zzzz nonexistent qqqq") == []
    assert reg.search("Jupiter Moon", verified_only=True) == []  # nothing verified exists
