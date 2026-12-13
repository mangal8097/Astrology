"""Phase 2 tests. Expected values are derived by hand from the stated Parashari rules,
not copied from the code under test."""
import itertools
from datetime import datetime

import pytest

from rishidrishti.astronomy.panchanga import whole_sign_house
from rishidrishti.chart import constants as C
from rishidrishti.chart import dasha, dignity, drishti, vargas
from rishidrishti.chart.builder import ChartConfig, birth_time_sweep, build_chart

ARIES, TAURUS, GEMINI, CANCER, LEO, VIRGO, LIBRA, SCORPIO, SAG, CAPRI, AQUA, PISCES = range(12)


# ---------------------------------------------------------------- vargas
@pytest.mark.parametrize("lon,expected", [
    (0.0, ARIES), (3.34, TAURUS), (30.0, CAPRI),  # Taurus (fixed) starts from 9th = Capricorn
    (60.0, LIBRA),  # Gemini (dual) starts from 5th = Libra
    (90.0, CANCER),  # Cancer (movable) starts from itself
    (359.99, PISCES),  # Pisces is dual -> starts Cancer; 9th part = Cancer+8 = Pisces (vargottama)
])
def test_navamsha_known_starts(lon, expected):
    assert vargas.d9_navamsha(lon) == expected


def test_navamsha_each_sign_cycles_through_nine_consecutive_signs():
    for r in range(12):
        seq = [vargas.d9_navamsha(30 * r + 3.3333333 * k + 0.01) for k in range(9)]
        assert all((seq[i + 1] - seq[i]) % 12 == 1 for i in range(8))


def test_navamsha_boundary_exactly_10_over_3_degrees():
    # 10/3 deg is the Aries part-1/part-2 boundary: must belong to part 2 (Taurus) not float-noise part 1
    assert vargas.d9_navamsha(10.0 / 3.0) == TAURUS


def test_dashamsha_odd_from_self_even_from_ninth():
    assert vargas.d10_dashamsha(0.5) == ARIES
    assert vargas.d10_dashamsha(30.5) == CAPRI  # Taurus -> 9th from Taurus
    assert vargas.d10_dashamsha(33.5) == AQUA  # second part -> next sign


def test_hora_parashari():
    assert vargas.d2_hora(5.0) == LEO  # odd sign first half: Sun
    assert vargas.d2_hora(20.0) == CANCER  # odd sign second half: Moon
    assert vargas.d2_hora(35.0) == CANCER  # even sign first half: Moon
    assert vargas.d2_hora(50.0) == LEO


def test_drekkana_and_others():
    assert [vargas.d3_drekkana(x) for x in (5, 15, 25)] == [ARIES, LEO, SAG]
    assert [vargas.d4_chaturthamsha(x) for x in (1, 8, 16, 24)] == [ARIES, CANCER, LIBRA, CAPRI]
    assert vargas.d7_saptamsha(1.0) == ARIES and vargas.d7_saptamsha(31.0) == SCORPIO  # even: from 7th
    assert vargas.d12_dwadashamsha(2.6) == TAURUS


def test_unknown_and_planned_vargas():
    with pytest.raises(ValueError, match="planned"):
        vargas.varga_rashi("D60", 10.0)
    with pytest.raises(ValueError):
        vargas.varga_rashi("D99", 10.0)


# ---------------------------------------------------------------- dignity
def test_exalt_debil_own_mt():
    assert dignity.dignity("sun", ARIES, 10.0) == "exalted"
    assert dignity.dignity("saturn", ARIES, 20.0) == "debilitated"
    assert dignity.dignity("sun", LEO, 5.0) == "moolatrikona"
    assert dignity.dignity("sun", LEO, 25.0) == "own_sign"
    assert dignity.dignity("mars", ARIES, 5.0) == "moolatrikona"
    assert dignity.dignity("mars", ARIES, 15.0) == "own_sign"
    assert dignity.dignity("mars", SCORPIO, 5.0) == "own_sign"
    assert dignity.dignity("jupiter", PISCES, 5.0) == "own_sign"
    assert dignity.dignity("venus", VIRGO, 5.0) == "debilitated"


def test_debilitation_is_opposite_of_exaltation():
    for p, (r, d) in C.EXALTATION.items():
        assert C.DEBILITATION[p] == ((r + 6) % 12, d)


def test_precedence_documented_exaltation_sign_beats_moolatrikona():
    # Moon (Taurus) and Mercury (Virgo) share exaltation and MT signs; sign-level exaltation wins.
    assert dignity.dignity("moon", TAURUS, 10.0) == "exalted"
    assert dignity.dignity("mercury", VIRGO, 17.0) == "exalted"


def test_nodes_not_assigned():
    assert dignity.dignity("rahu", GEMINI, 10.0) == "not_assigned"


def test_friend_enemy_sign():
    assert dignity.dignity("sun", CANCER, 5.0) == "in_friend_sign"  # Moon is friend of Sun
    assert dignity.dignity("sun", CAPRI, 5.0) == "in_enemy_sign"  # Saturn
    assert dignity.dignity("moon", LIBRA, 5.0) == "in_neutral_sign"  # Venus: Moon has no enemy, Venus not friend


def test_compound_relation():
    # Sun & Jupiter natural friends; Jupiter 5th from Sun's sign (not in 2,3,4,10,11,12) => temporal enemy => net 0
    assert dignity.compound_relation("sun", ARIES, "jupiter", LEO) == "neutral"
    assert dignity.compound_relation("sun", ARIES, "jupiter", TAURUS) == "great_friend"
    assert dignity.compound_relation("saturn", ARIES, "sun", LEO) == "great_enemy"  # 5th: temporal enemy


def test_combustion_orbs_direct_vs_retro():
    assert dignity.is_combust("mercury", 110.0, 100.0, retrograde=False)  # 10 < 14
    assert not dignity.is_combust("mercury", 113.0, 100.0, retrograde=True)  # 13 !< 12
    assert dignity.is_combust("mercury", 113.0, 100.0, retrograde=False)  # 13 < 14
    assert not dignity.is_combust("venus", 109.0, 100.0, retrograde=True)  # 9 !< 8
    assert dignity.is_combust("venus", 109.0, 100.0, retrograde=False)  # 9 < 10
    assert not dignity.is_combust("sun", 100.0, 100.0, False)
    assert dignity.is_combust("mars", 1.0, 355.0, False)  # wrap-around: 6 deg


def test_combustion_orbs_are_configurable():
    assert not dignity.is_combust("mars", 110.0, 100.0, False, orbs={"mars": (5.0, 5.0)})


# ---------------------------------------------------------------- drishti
def test_graha_drishti_houses():
    assert drishti.graha_drishti_houses("sun") == (7,)
    assert drishti.graha_drishti_houses("mars") == (4, 7, 8)
    assert drishti.graha_drishti_houses("jupiter") == (5, 7, 9)
    assert drishti.graha_drishti_houses("saturn") == (3, 7, 10)
    assert drishti.graha_drishti_houses("rahu") == ()  # school-dependent default
    assert drishti.graha_drishti_houses("rahu", "5_7_9") == (5, 7, 9)


def test_graha_aspects_mars_in_aries():
    a = drishti.graha_aspects({"mars": ARIES, "x_cancer": CANCER, "x_libra": LIBRA,
                               "x_scorpio": SCORPIO, "x_leo": LEO})
    assert a["mars"] == ["x_cancer", "x_libra", "x_scorpio"]


def test_rashi_drishti_jaimini():
    assert drishti.rashi_drishti_signs(ARIES) == (LEO, SCORPIO, AQUA)  # fixed except adjacent Taurus
    assert drishti.rashi_drishti_signs(TAURUS) == (CANCER, LIBRA, CAPRI)  # movable except adjacent Aries
    assert drishti.rashi_drishti_signs(GEMINI) == (VIRGO, SAG, PISCES)  # other duals
    # symmetry: if A aspects B then B aspects A
    for a in range(12):
        for b in drishti.rashi_drishti_signs(a):
            assert a in drishti.rashi_drishti_signs(b)


# ---------------------------------------------------------------- vimshottari
def test_vimshottari_constants():
    assert sum(C.VIMSHOTTARI_YEARS.values()) == 120
    assert C.VIMSHOTTARI_ORDER[0] == "ketu" and len(set(C.VIMSHOTTARI_ORDER)) == 9


def test_nakshatra_lord_boundaries():
    assert dasha.nakshatra_lord(0.0) == "ketu"  # Ashwini
    assert dasha.nakshatra_lord(13.34) == "venus"  # Bharani
    assert dasha.nakshatra_lord(359.9) == "mercury"  # Revati
    assert dasha.nakshatra_lord(120.0) == "ketu"  # Magha (index 9) cycles back to Ketu


def test_every_exact_nakshatra_boundary_belongs_to_the_later_nakshatra():
    # Regression: plain floor division by 360/27 misplaced 9 of 27 boundaries (e.g. 120.0 -> 8).
    from rishidrishti.astronomy.ephemeris import nakshatra_position

    for k in range(27):
        for p in range(4):
            lon = (k * 4 + p) * 10.0 / 3.0  # exact pada boundary
            nak, pada, frac = nakshatra_position(lon)
            assert (nak, pada) == (k, p + 1), (lon, nak, pada)
            assert frac == pytest.approx(p / 4.0, abs=1e-6)
    assert nakshatra_position(359.9999999999)[0] == 26
    assert nakshatra_position(360.0)[0] == 0  # wraps


def test_balance_at_birth():
    moon = 10.0  # 75% through Ashwini -> 25% of Ketu's 7 years remain = 1.75 y
    mds = dasha.mahadashas(moon, 2_450_000.0)
    first = mds[0]
    assert first.lord == "ketu"
    assert (first.end_jd - 2_450_000.0) / 365.25 == pytest.approx(1.75, abs=1e-9)
    assert (first.end_jd - first.start_jd) / 365.25 == pytest.approx(7.0, abs=1e-9)


def test_mahadasha_sequence_and_contiguity():
    mds = dasha.mahadashas(0.0, 2_450_000.0)
    assert [m.lord for m in mds[:9]] == list(C.VIMSHOTTARI_ORDER)
    for a, b in itertools.pairwise(mds):
        assert a.end_jd == pytest.approx(b.start_jd)
    assert mds[-1].end_jd >= 2_450_000.0 + 120 * 365.25


def test_antardashas_partition_the_mahadasha():
    md = dasha.mahadashas(0.0, 2_450_000.0)[2]  # Sun mahadasha
    ads = dasha.antardashas(md)
    assert ads[0].lord == md.lord and len(ads) == 9
    assert sum(a.end_jd - a.start_jd for a in ads) == pytest.approx(md.end_jd - md.start_jd)
    # Sun/Sun = 6*6/120 years = 0.3 y
    assert (ads[0].end_jd - ads[0].start_jd) / 365.25 == pytest.approx(0.3)
    assert ads[-1].end_jd == pytest.approx(md.end_jd)


def test_pratyantar_partition():
    md = dasha.mahadashas(0.0, 2_450_000.0)[1]
    ad = dasha.antardashas(md)[3]
    pds = dasha.pratyantardashas(ad)
    assert pds[0].lord == ad.lord
    assert pds[-1].end_jd == pytest.approx(ad.end_jd)


def test_active_periods_and_year_convention():
    jd0 = 2_450_000.0
    mds = dasha.mahadashas(0.0, jd0)
    md, ad, pd = dasha.active_periods(mds, jd0 + 8 * 365.25)  # 7y Ketu done -> Venus mahadasha
    assert md.lord == "venus" and ad.start_jd <= jd0 + 8 * 365.25 < ad.end_jd
    assert pd.start_jd <= jd0 + 8 * 365.25 < pd.end_jd
    # 360-day convention shifts the boundary
    md360 = dasha.mahadashas(0.0, jd0, year_days=360.0)
    assert md360[0].end_jd - jd0 == pytest.approx(7 * 360.0)
    with pytest.raises(ValueError):
        dasha.active_periods(mds, jd0 - 10)


# ---------------------------------------------------------------- full chart
UTC_J2000 = {"local": datetime(2000, 1, 1, 12, 0), "lat": 28.6139, "lon": 77.2090, "utc_offset_hours": 0.0}


def test_chart_j2000_known_facts():
    c = build_chart(UTC_J2000["local"], UTC_J2000["lat"], UTC_J2000["lon"], utc_offset_hours=0.0)
    sun, moon = c.planets["sun"].position, c.planets["moon"].position
    assert sun.rashi_index == SAG and sun.degree_in_rashi == pytest.approx(16.516, abs=0.01)
    assert moon.rashi_index == LIBRA and (moon.nakshatra_index, moon.nakshatra_pada) == (14, 4)  # Swati 4
    assert c.mahadashas[0].lord == "rahu"  # Swati's lord
    assert c.panchanga["nakshatra"] == "Swati"
    assert c.provenance.ephemeris.kernel_sha256
    assert c.provenance.ayanamsha_value_deg == pytest.approx(23.853, abs=0.01)


def test_chart_internal_consistency():
    c = build_chart(datetime(1990, 6, 15, 12, 0), 28.6139, 77.2090, tz_name="Asia/Kolkata")
    for n, p in c.planets.items():
        assert p.house == whole_sign_house(p.position.sidereal_lon, c.lagna_sidereal), n
        assert p.varga_rashis["D1"] == p.position.rashi_index
    r, k = c.planets["rahu"].position, c.planets["ketu"].position
    assert (k.sidereal_lon - r.sidereal_lon) % 360 == pytest.approx(180.0)
    assert c.varga_lagna["D1"] == c.lagna_rashi
    assert c.provenance.time.utc_iso.startswith("1990-06-15T06:30:00")
    assert c.planets["saturn"].position.retrograde and c.planets["saturn"].dignity == "own_sign"


def test_chart_config_is_recorded_and_validated():
    cfg = ChartConfig(dasha_year_days=360.0, node_type="true")
    c = build_chart(datetime(2000, 1, 1, 12), 28.6, 77.2, utc_offset_hours=0.0, config=cfg)
    assert c.config.dasha_year_days == 360.0 and "nodes=true" in c.provenance.method
    with pytest.raises(ValueError, match="whole_sign"):
        build_chart(datetime(2000, 1, 1, 12), 28.6, 77.2, utc_offset_hours=0.0,
                    config=ChartConfig(house_system="placidus"))
    with pytest.raises(ValueError, match="planned"):
        build_chart(datetime(2000, 1, 1, 12), 28.6, 77.2, utc_offset_hours=0.0,
                    config=ChartConfig(ayanamsha="raman"))


# ---------------------------------------------------------------- uncertainty sweep
def test_sweep_zero_window_is_single_stable_sample():
    s = birth_time_sweep(datetime(1990, 6, 15, 12, 0), 28.6139, 77.2090, plus_minus_minutes=0,
                         tz_name="Asia/Kolkata")
    assert s.n_samples == 1 and all(s.stable.values())


def test_sweep_exposes_fragile_lagna_but_stable_moon():
    s = birth_time_sweep(datetime(1990, 6, 15, 12, 0), 28.6139, 77.2090, plus_minus_minutes=20,
                         step_minutes=5, tz_name="Asia/Kolkata", eval_jd_offset_days=30 * 365.25)
    assert s.n_samples == 9
    assert not s.stable["lagna_rashi"]  # lagna changes sign inside the window (observed 1990-06-15 Delhi)
    assert s.stable["moon_rashi"] and s.stable["moon_nakshatra_pada"]
    assert s.stable["md_ad_at_offset"]


def test_sweep_wide_window_moon_nakshatra_changes():
    s = birth_time_sweep(datetime(1990, 6, 15, 12, 0), 28.6139, 77.2090, plus_minus_minutes=600,
                         step_minutes=30, tz_name="Asia/Kolkata")
    assert not s.stable["moon_nakshatra_pada"]  # Moon moves ~0.5 deg/h -> crosses pada edges in 20 h
