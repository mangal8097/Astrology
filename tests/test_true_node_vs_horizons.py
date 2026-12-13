"""The osculating ('true') lunar node, checked against NASA/JPL Horizons.

Horizons reports, for the Moon, the osculating orbital elements in the J2000 ecliptic. The two
tests below use that data in two different ways:

1. `_moon_node_j2000_ecliptic` is compared directly with Horizons' ascending-node longitude OM.
2. `true_node_longitude` (what charts use: true ecliptic of date, nutation included) is compared
   with an expectation built ONLY from Horizons' OM and IN plus an independent rotation to the
   ecliptic of date (Meeus' precession angles, Astronomical Algorithms 2e ch. 21) and IAU 2000A
   nutation in longitude.

Regression history: the first implementation treated Skyfield's of-date ecliptic as J2000 and added
precession and nutation again; it was off by up to ~7000 arcsec at the ends of the kernel span.
Neither test is a comparison with Swiss Ephemeris or any published table of the 'true node', which
is defined and smoothed differently by different software.
"""
import json
import math
from pathlib import Path

import numpy as np
import pytest

from rishidrishti.astronomy import ayanamsha as aya
from rishidrishti.astronomy import ephemeris as E
from rishidrishti.astronomy.timeutil import timescale

FX = json.loads((Path(__file__).parent / "fixtures" / "horizons_moon_node.json").read_text())
ROWS = FX["rows"]
ARCSEC = math.pi / (180 * 3600)

# Observed agreement is < 0.1 arcsec for the J2000 comparison and < 1 arcsec of-date (the residual
# is the Meeus polynomial vs Skyfield's IAU 2006 precession). 5 arcsec leaves headroom for kernel
# differences (Horizons used DE441, this project DE440s) while still failing for any real error,
# which is orders of magnitude larger (the old bug: thousands of arcsec).
TOL_ARCSEC = 5.0


def _rot1(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, s], [0, -s, c]])


def _rot3(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])


def _j2000_to_date(vec, t_cy):
    """Rotate a vector from the J2000 ecliptic to the mean ecliptic of date (Meeus ch. 21)."""
    big_pi = math.radians(174.876384) - 869.8089 * ARCSEC * t_cy + 0.03536 * ARCSEC * t_cy**2
    small_pi = 47.0029 * ARCSEC * t_cy - 0.03302 * ARCSEC * t_cy**2 + 0.000060 * ARCSEC * t_cy**3
    p = 5029.0966 * ARCSEC * t_cy + 1.11113 * ARCSEC * t_cy**2 - 0.000006 * ARCSEC * t_cy**3
    return _rot3(-(big_pi + p)) @ _rot1(small_pi) @ _rot3(big_pi) @ vec


def test_fixture_is_chronological_and_spans_the_kernel():
    jds = [r["jd_tdb"] for r in ROWS]
    assert jds == sorted(jds) and len(set(jds)) == len(jds) >= 10
    assert jds[0] < 2400000 and jds[-1] > 2490000  # 1850s .. 2130s: both ends of DE440s
    # the node regresses ~19.3 deg/year, so OM must not look like a smooth function of the row index
    assert all(0 <= r["om_deg"] < 360 and 4.9 < r["in_deg"] < 5.4 for r in ROWS)


@pytest.mark.parametrize("row", ROWS, ids=lambda r: f"jd{r['jd_tdb']:.2f}")
def test_j2000_node_matches_horizons_OM(row):
    t = timescale().tdb_jd(row["jd_tdb"])
    diff = E.signed_diff(E._moon_node_j2000_ecliptic(t), row["om_deg"]) * 3600
    assert abs(diff) < TOL_ARCSEC, f"{diff:.2f} arcsec"


@pytest.mark.parametrize("row", ROWS, ids=lambda r: f"jd{r['jd_tdb']:.2f}")
def test_of_date_node_matches_independent_expectation(row):
    om, inc = math.radians(row["om_deg"]), math.radians(row["in_deg"])
    h = np.array([math.sin(inc) * math.sin(om), -math.sin(inc) * math.cos(om), math.cos(inc)])
    hd = _j2000_to_date(h, (row["jd_tdb"] - 2451545.0) / 36525.0)
    mean_equinox_node = math.degrees(math.atan2(hd[0], -hd[1])) % 360
    expected = (mean_equinox_node + aya.nutation_in_longitude_deg(row["jd_tdb"])) % 360
    # true_node_longitude takes UT; convert the TDB epoch to the equivalent UT1 JD.
    jd_ut = float(timescale().tdb_jd(row["jd_tdb"]).ut1)
    diff = E.signed_diff(E.true_node_longitude(jd_ut), expected) * 3600
    assert abs(diff) < TOL_ARCSEC, f"{diff:.2f} arcsec"


def test_no_double_precession():
    """Guards the historical bug. The of-date node must differ from the J2000 node by the
    precession of the ecliptic frame ONCE (~1 deg per 72 years), not twice.

    The shift is not exactly general precession in longitude: the node lies on a plane tilted ~5 deg
    to the ecliptic, so the moving ecliptic changes it slightly differently (hundreds of arcsec over a
    century). That is why the exact comparison is the Horizons-based test above; this test only pins
    the magnitude. Double counting would give ~2x the shift."""
    for jd, yrs in ((2469000.5, 47.8), (2500000.5, 132.7)):
        t = timescale().tdb_jd(jd)
        shift = E.signed_diff(E._moon_node(t, E.ecliptic_frame), E._moon_node_j2000_ecliptic(t)) * 3600
        one_precession = 50.29 * yrs
        assert abs(shift - one_precession) < 0.15 * one_precession, (shift, one_precession)
        assert abs(shift - 2 * one_precession) > 0.5 * one_precession


def test_true_node_stays_near_mean_node():
    """Sanity bound, independent of Horizons: the osculating node oscillates ~+-1.7 deg about the mean."""
    for jd in range(2451545, 2451545 + 6800, 97):
        t = timescale().ut1_jd(float(jd))
        mean = (E.mean_node_longitude(float(t.tt)) + aya.nutation_in_longitude_deg(float(t.tt))) % 360
        assert abs(E.signed_diff(E.true_node_longitude(float(jd)), mean)) < 2.2


def test_chart_with_true_node_uses_the_fixed_function():
    pos = E.compute_body("rahu", 2460389.63, node_type="true")
    ref = (E.true_node_longitude(2460389.63)) % 360
    tropical = pos.tropical_lon
    assert abs(E.signed_diff(tropical, ref)) < 1e-9
