from datetime import UTC, datetime

import pytest

from rishidrishti.astronomy import ayanamsha as aya
from rishidrishti.astronomy.ephemeris import compute_body, mean_node_longitude, true_node_longitude
from rishidrishti.astronomy.timeutil import to_time_input


def test_lahiri_reproduces_swiss_ephemeris_constant_at_t0():
    L = aya.LAHIRI
    assert aya.mean_ayanamsha(L, L.t0_jd_tt) == pytest.approx(23.250182778 - 0.004658035, abs=1e-9)


def test_lahiri_true_value_at_t0_matches_crc_23d15m():
    L = aya.LAHIRI
    assert aya.true_ayanamsha(L, L.t0_jd_tt) == pytest.approx(23.25, abs=0.001)  # CRC 23d15'00"


def test_lahiri_at_j2000_is_about_23d51m():
    assert aya.mean_ayanamsha(aya.LAHIRI, 2451545.0) == pytest.approx(23.857, abs=0.005)


def test_precession_rate_is_about_50_29_arcsec_per_year():
    L = aya.LAHIRI
    rate = (aya.mean_ayanamsha(L, 2451545.0 + 36525) - aya.mean_ayanamsha(L, 2451545.0 - 36525)) / 2
    assert rate * 3600 == pytest.approx(5029.1, abs=2.0)  # arcsec per Julian century


def test_unimplemented_ayanamsha_is_refused_not_approximated():
    with pytest.raises(ValueError, match="planned"):
        aya.get_definition("raman")


def test_sidereal_sun_at_j2000():
    sun = compute_body("sun", 2451545.0)
    assert sun.rashi_index == 8  # Dhanu
    assert sun.sidereal_lon == pytest.approx(256.516, abs=0.01)


def test_saturn_retrograde_at_j2000_and_nodes_always_retrograde_mean():
    assert compute_body("saturn", 2451545.0).retrograde
    assert compute_body("rahu", 2451545.0).lon_speed_deg_per_day < 0


def test_ketu_opposite_rahu():
    r, k = compute_body("rahu", 2451545.0), compute_body("ketu", 2451545.0)
    assert (k.tropical_lon - r.tropical_lon) % 360 == pytest.approx(180.0)


def test_mean_node_j2000_meeus():
    assert mean_node_longitude(2451545.0) == pytest.approx(125.0445479, abs=1e-6)


def test_true_node_within_two_degrees_of_mean():
    d = (true_node_longitude(2451545.0) - mean_node_longitude(2451545.0) + 180) % 360 - 180
    assert abs(d) < 2.0


def test_nakshatra_pada_arithmetic():
    # Sun J2000 sidereal 256.516 => 256.516/13.3333 = 19.24 -> Purva Ashadha(19, 0-based), pada 1
    s = compute_body("sun", 2451545.0)
    assert (s.nakshatra_index, s.nakshatra_pada) == (19, 1)


# ---- time handling ----
def test_ist_conversion_and_jd():
    t = to_time_input(datetime(2000, 1, 1, 17, 30), tz_name="Asia/Kolkata")
    assert t.utc_iso.startswith("2000-01-01T12:00:00")
    # jd_ut is true UT1, which at 2000-01-01 is UTC + 0.355 s (4.1e-6 d) per IERS.
    assert t.jd_ut == pytest.approx(2451545.0 + 0.355 / 86400, abs=0.02 / 86400)
    assert t.delta_t_seconds == pytest.approx(63.8, abs=0.5)


def test_fixed_offset_and_exclusivity():
    assert to_time_input(datetime(2000, 1, 1, 12), utc_offset_hours=0).jd_ut == pytest.approx(2451545.0)
    with pytest.raises(ValueError):
        to_time_input(datetime(2000, 1, 1, 12))
    with pytest.raises(ValueError):
        to_time_input(datetime(2000, 1, 1, 12), tz_name="UTC", utc_offset_hours=0)


def test_historical_india_war_time_is_not_silently_ist():
    # India ran +06:30 'War Time' in 1942-45; tzdata should reflect a non-IST offset.
    t = to_time_input(datetime(1943, 6, 1, 12), tz_name="Asia/Kolkata")
    assert t.utc_offset_hours == 6.5
    assert any("Pre-1970" in w for w in t.warnings)


def test_dst_gap_rejected_and_fold_warned():
    with pytest.raises(ValueError, match="DST gap"):
        to_time_input(datetime(2024, 3, 10, 2, 30), tz_name="America/New_York")
    t = to_time_input(datetime(2024, 11, 3, 1, 30), tz_name="America/New_York")
    assert any("Ambiguous" in w for w in t.warnings)


def test_aware_datetime_rejected():
    with pytest.raises(ValueError):
        to_time_input(datetime(2000, 1, 1, tzinfo=UTC), tz_name="UTC")
