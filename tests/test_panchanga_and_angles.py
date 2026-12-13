import math
from datetime import UTC, datetime

import pytest
from skyfield.positionlib import Apparent  # noqa: F401

from rishidrishti.astronomy import panchanga as pg
from rishidrishti.astronomy.timeutil import timescale


def _altaz_of_ecliptic_point(lon_deg, jd_ut, lat, lon):
    """Independent check: alt/az of an ecliptic-of-date point (lat 0) via equatorial conversion
    and Skyfield's sidereal time (not the module's own ascendant formula)."""
    ts = timescale()
    t = ts.ut1_jd(jd_ut)
    eps = math.radians(pg.angles(jd_ut, lat, lon).true_obliquity_deg)
    L = math.radians(lon_deg)
    ra = math.atan2(math.sin(L) * math.cos(eps), math.cos(L))
    dec = math.asin(math.sin(eps) * math.sin(L))
    lst = math.radians((float(t.gast) * 15 + lon) % 360)
    H = lst - ra
    phi = math.radians(lat)
    sin_alt = math.sin(phi) * math.sin(dec) + math.cos(phi) * math.cos(dec) * math.cos(H)
    alt = math.degrees(math.asin(sin_alt))
    az = math.degrees(math.atan2(-math.sin(H) * math.cos(dec),
                                 math.cos(phi) * math.sin(dec) - math.sin(phi) * math.cos(dec) * math.cos(H))) % 360
    return alt, az


@pytest.mark.parametrize("lat,lon", [(28.6, 77.2), (-33.9, 151.2), (51.5, -0.1), (0.0, 0.0), (13.1, 80.3)])
@pytest.mark.parametrize("jd", [2451545.0, 2451545.37, 2451545.71, 2460000.1, 2440000.9])
def test_ascendant_lies_on_eastern_horizon(lat, lon, jd):
    a = pg.angles(jd, lat, lon)
    alt, az = _altaz_of_ecliptic_point(a.ascendant_tropical, jd, lat, lon)
    assert abs(alt) < 1e-6
    assert 0 < az < 180  # east half


@pytest.mark.parametrize("jd", [2451545.0, 2457000.3, 2445000.8])
def test_midheaven_on_meridian_south_of_zenith_for_northern_lat(jd):
    a = pg.angles(jd, 40.0, -75.0)
    alt, az = _altaz_of_ecliptic_point(a.midheaven_tropical, jd, 40.0, -75.0)
    assert abs(az - 180) < 1e-6 and alt > 0


def test_house_whole_sign():
    assert pg.whole_sign_house(95.0, 10.0) == 4
    assert pg.whole_sign_house(5.0, 350.0) == 2
    assert pg.whole_sign_house(10.0, 10.0) == 1


def test_tithi_at_known_new_and_full_moon():
    # New Moon 2024-04-08 18:21 UTC; Full Moon 2024-03-25 07:00 UTC (US eclipse / Lunar eclipse dates)
    ts = timescale()
    new = pg.panchanga(float(ts.utc(2024, 4, 8, 18, 21).ut1))
    full = pg.panchanga(float(ts.utc(2024, 3, 25, 7, 0).ut1))
    # elongation within 1 degree of 0 (either side of the wrap)
    assert min(new.moon_sun_elongation, 360 - new.moon_sun_elongation) < 1.0
    assert new.tithi in (30, 1)
    assert abs(full.moon_sun_elongation - 180) < 1.0
    assert full.tithi in (15, 16)


def test_karana_structure():
    assert pg.karana_name(0) == "Kimstughna"
    assert [pg.karana_name(i) for i in (57, 58, 59)] == ["Shakuni", "Chatushpada", "Naga"]
    assert pg.karana_name(1) == "Bava" and pg.karana_name(7) == "Vishti" and pg.karana_name(8) == "Bava"


def test_nakshatra_and_yoga_name_tables_complete():
    assert len(pg.NAKSHATRA_NAMES) == 27 and len(pg.YOGA_NAMES) == 27 and len(pg.RASHI_NAMES) == 12


def test_civil_weekday_of_j2000_is_saturday():
    # 2000-01-01 was a Saturday
    assert pg.panchanga(2451545.0).weekday_civil == "Shanivara"


def test_sunrise_delhi_matches_horizons_within_convention_difference():
    # Reference: NASA/JPL Horizons rise/transit/set for 28.6139N 77.2090E, 2024-03-20:
    # rise flagged at 00:53 UT (minute resolution; its refraction threshold differs slightly
    # from the conventional -0.8333 deg used here). At that row the airless Sun elevation was
    # -1.25 deg, rising ~0.22 deg/min, so -0.8333 deg is reached ~1.9 min later (~00:54:54 UT).
    events = pg.sun_events(28.6139, 77.2090, datetime(2024, 3, 19, 20, 0, tzinfo=UTC), 24)
    rise = next(t for k, t in events if k == "sunrise")
    minutes_utc = rise.hour * 60 + rise.minute + rise.second / 60
    assert rise.date().isoformat() == "2024-03-20"
    assert abs(minutes_utc - 53.0) <= 3.0  # 00:53 UT +/- 3 min
    assert 53.0 < minutes_utc < 56.0  # and after Horizons' earlier threshold, as derived above


def test_vedic_vara_before_sunrise_belongs_to_previous_day():
    # Delhi 2024-03-20 (Wednesday). 05:00 IST is before sunrise -> still Tuesday (Mangalavara).
    before = datetime(2024, 3, 19, 23, 30, tzinfo=UTC)  # 05:00 IST Mar 20
    after = datetime(2024, 3, 20, 3, 30, tzinfo=UTC)  # 09:00 IST Mar 20
    assert pg.vedic_vara(before, 28.6139, 77.2090)[0] == "Mangalavara"
    assert pg.vedic_vara(after, 28.6139, 77.2090)[0] == "Budhavara"


def test_polar_no_sunrise_warns():
    _name, sunrise, warns = pg.vedic_vara(datetime(2024, 6, 21, 12, tzinfo=UTC), 78.0, 15.0)
    assert sunrise is None and warns
