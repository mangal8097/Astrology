"""Panchanga elements and horizon/ascendant geometry. All deterministic.

Definitions (standard; see docs/math_definitions.md):
  tithi     = floor(((lon_moon - lon_sun) mod 360) / 12) + 1         (1..30)
  karana    = floor(((lon_moon - lon_sun) mod 360) / 6)  (0..59; half-tithi)
  yoga      = floor(((sid_sun + sid_moon) mod 360) / (360/27)) + 1   (1..27)
  nakshatra = floor(sid_moon / (360/27))                             (0..26)
  vara      = weekday of the *Vedic day*, which begins at local sunrise.
Ascendant (Meeus, Astronomical Algorithms 2e, ch.14 eq. 14.2):
  ASC = atan2(cos RAMC, -(sin RAMC cos eps + tan phi sin eps))
  MC  = atan2(sin RAMC, cos RAMC cos eps)
with RAMC = local apparent sidereal time and eps the true obliquity.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from skyfield import almanac, nutationlib
from skyfield.api import wgs84

from . import ephemeris as eph
from .timeutil import timescale

TITHI_NAMES = [
    "Pratipada", "Dvitiya", "Tritiya", "Chaturthi", "Panchami", "Shashthi", "Saptami",
    "Ashtami", "Navami", "Dashami", "Ekadashi", "Dvadashi", "Trayodashi", "Chaturdashi",
]
NAKSHATRA_NAMES = [
    "Ashwini", "Bharani", "Krittika", "Rohini", "Mrigashira", "Ardra", "Punarvasu", "Pushya",
    "Ashlesha", "Magha", "Purva Phalguni", "Uttara Phalguni", "Hasta", "Chitra", "Swati",
    "Vishakha", "Anuradha", "Jyeshtha", "Mula", "Purva Ashadha", "Uttara Ashadha", "Shravana",
    "Dhanishta", "Shatabhisha", "Purva Bhadrapada", "Uttara Bhadrapada", "Revati",
]
YOGA_NAMES = [
    "Vishkambha", "Priti", "Ayushman", "Saubhagya", "Shobhana", "Atiganda", "Sukarma", "Dhriti",
    "Shula", "Ganda", "Vriddhi", "Dhruva", "Vyaghata", "Harshana", "Vajra", "Siddhi",
    "Vyatipata", "Variyana", "Parigha", "Shiva", "Siddha", "Sadhya", "Shubha", "Shukla",
    "Brahma", "Indra", "Vaidhriti",
]
MOVABLE_KARANAS = ["Bava", "Balava", "Kaulava", "Taitila", "Gara", "Vanija", "Vishti"]
VARA_NAMES = ["Ravivara", "Somavara", "Mangalavara", "Budhavara", "Guruvara", "Shukravara", "Shanivara"]
RASHI_NAMES = [
    "Mesha", "Vrishabha", "Mithuna", "Karka", "Simha", "Kanya",
    "Tula", "Vrishchika", "Dhanu", "Makara", "Kumbha", "Meena",
]


def tithi_name(n: int) -> str:
    paksha = "Shukla" if n <= 15 else "Krishna"
    if n == 15:
        return "Purnima"
    if n == 30:
        return "Amavasya"
    return f"{paksha} {TITHI_NAMES[(n - 1) % 15]}"


def karana_name(k: int) -> str:
    """k = 0..59 half-tithi index since the new moon."""
    if k == 0:
        return "Kimstughna"
    if k >= 57:
        return ["Shakuni", "Chatushpada", "Naga"][k - 57]
    return MOVABLE_KARANAS[(k - 1) % 7]


@dataclass(frozen=True)
class Panchanga:
    tithi: int
    tithi_name: str
    karana_index: int
    karana_name: str
    yoga: int
    yoga_name: str
    nakshatra_index: int
    nakshatra_name: str
    pada: int
    moon_sun_elongation: float
    weekday_civil: str


def panchanga(jd_ut: float, ayanamsha_key: str = "lahiri") -> Panchanga:
    sun = eph.compute_body("sun", jd_ut, ayanamsha_key)
    moon = eph.compute_body("moon", jd_ut, ayanamsha_key)
    elong = (moon.tropical_lon - sun.tropical_lon) % 360.0
    tithi = int(elong // 12) + 1
    k = int(elong // 6)
    yoga = eph.nakshatra_index((sun.sidereal_lon + moon.sidereal_lon) % 360.0)
    nak = moon.nakshatra_index
    wd = int((jd_ut + 1.5) % 7)  # 0=Sunday for the civil (UT) day of jd_ut
    return Panchanga(
        tithi=tithi, tithi_name=tithi_name(tithi), karana_index=k, karana_name=karana_name(k),
        yoga=yoga + 1, yoga_name=YOGA_NAMES[yoga], nakshatra_index=nak,
        nakshatra_name=NAKSHATRA_NAMES[nak], pada=moon.nakshatra_pada,
        moon_sun_elongation=elong, weekday_civil=VARA_NAMES[wd],
    )


# ---------------------------------------------------------------- sunrise / vara
@dataclass(frozen=True)
class SunEvents:
    sunrise_utc: datetime | None
    sunset_utc: datetime | None
    definition: str = "upper limb, standard -0.8333 deg geometric altitude (no refraction model beyond that)"


def sun_events(lat: float, lon: float, date_utc_start: datetime, hours: float = 36.0) -> list[tuple[str, datetime]]:
    """Sunrise/sunset events (UTC) in [start, start+hours]. Skyfield almanac, JPL DE440s."""
    ts = timescale()
    loc = wgs84.latlon(lat, lon)
    t0 = ts.from_datetime(date_utc_start.astimezone(UTC))
    t1 = ts.from_datetime((date_utc_start + timedelta(hours=hours)).astimezone(UTC))
    f = almanac.sunrise_sunset(eph._eph(), loc)
    times, ups = almanac.find_discrete(t0, t1, f)
    return [("sunrise" if up else "sunset", t.utc_datetime()) for t, up in zip(times, ups)]


def vedic_vara(birth_utc: datetime, lat: float, lon: float) -> tuple[str, datetime | None, list[str]]:
    """Vara of the Vedic day containing `birth_utc` (day runs sunrise to next sunrise).

    Returns (vara name, governing sunrise UTC, warnings). If no sunrise is found (polar
    day/night) returns a civil-day fallback with an explicit warning.
    """
    birth_utc = birth_utc.astimezone(UTC)
    events = sun_events(lat, lon, birth_utc - timedelta(hours=40), hours=44)
    risings = [t for kind, t in events if kind == "sunrise" and t <= birth_utc]
    if not risings:
        wd = int((timescale().from_datetime(birth_utc).ut1 + 1.5) % 7)
        return VARA_NAMES[wd], None, ["No sunrise found (polar?) - civil-day vara used, not Vedic."]
    sunrise = max(risings)
    # weekday at the *local solar* calendar date of the sunrise: use local mean solar time.
    local = sunrise + timedelta(hours=lon / 15.0)
    wd = (local.weekday() + 1) % 7  # python Monday=0 -> Sunday=0
    return VARA_NAMES[wd], sunrise, []


# ---------------------------------------------------------------- ascendant & houses
@dataclass(frozen=True)
class Angles:
    local_sidereal_time_deg: float
    true_obliquity_deg: float
    ascendant_tropical: float
    midheaven_tropical: float
    ascendant_sidereal: float
    midheaven_sidereal: float
    ayanamsha_deg: float
    house_system: str
    note: str


def angles(jd_ut: float, lat: float, lon: float, ayanamsha_key: str = "lahiri") -> Angles:
    from . import ayanamsha as aya

    ts = timescale()
    t = ts.ut1_jd(jd_ut)
    gast_h = float(t.gast)  # Greenwich apparent sidereal time, hours
    ramc = math.radians((gast_h * 15.0 + lon) % 360.0)
    _, deps = nutationlib.iau2000a_radians(t)
    eps_mean = nutationlib.mean_obliquity(float(t.tdb)) / 3600.0
    eps = math.radians(eps_mean + math.degrees(float(deps)))
    phi = math.radians(lat)
    if abs(lat) > 66.0:
        note = "High latitude: ascendant is geometrically defined but unstable; interpret with caution."
    else:
        note = ""
    asc = math.degrees(math.atan2(math.cos(ramc), -(math.sin(ramc) * math.cos(eps) + math.tan(phi) * math.sin(eps)))) % 360.0
    mc = math.degrees(math.atan2(math.sin(ramc), math.cos(ramc) * math.cos(eps))) % 360.0
    ay = aya.true_ayanamsha(aya.get_definition(ayanamsha_key), float(t.tt))
    return Angles(
        local_sidereal_time_deg=math.degrees(ramc), true_obliquity_deg=math.degrees(eps),
        ascendant_tropical=asc, midheaven_tropical=mc,
        ascendant_sidereal=(asc - ay) % 360.0, midheaven_sidereal=(mc - ay) % 360.0,
        ayanamsha_deg=ay, house_system="whole_sign (Jyotisha default); cusps not computed",
        note=note,
    )


def whole_sign_house(body_sidereal_lon: float, asc_sidereal_lon: float) -> int:
    """House number 1..12 for a sidereal longitude, whole-sign houses from the lagna rashi."""
    return (int(body_sidereal_lon // 30) - int(asc_sidereal_lon // 30)) % 12 + 1
