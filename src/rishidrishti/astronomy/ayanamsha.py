"""Ayanamsha (sidereal zero-point) definitions.

Method (Swiss Ephemeris 2.10 default, sweph.c `swi_get_ayanamsa_ex` + `swe_get_ayanamsa_ex`,
read from the upstream source):
  1. Take the mean vernal point of date, precess it to the mean ecliptic of the reference
     epoch t0 (IAU 1976 precession for Lahiri).
  2. mean_ayanamsha(date) = ayan_t0 - longitude_of_that_point_at_t0.
  3. true_ayanamsha(date) = mean_ayanamsha(date) + nutation_in_longitude(date).
  4. sidereal_longitude = apparent_tropical_longitude - true_ayanamsha.
Step 3 cancels the nutation already inside apparent tropical longitudes, so sidereal
longitudes are effectively referred to the mean equinox of date (as in SE).

Registered definitions: only those whose constants and precession model are verified.
Raman / Krishnamurti / Fagan-Bradley use Newcomb precession and extra SE corrections and
are NOT implemented (planned) rather than approximated.

Constants - Lahiri: t0 = JD 2435553.5 (TT), ayan_t0 = 23.250182778 - 0.004658035 deg
(Calendar Reform Committee 1956, 23d15'00" true; minus 16.8" nutation of 1956-03-21),
from upstream sweph.h table row 1. Precession: IAU 1976 (Lieske et al. 1977).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from skyfield import nutationlib

ARCSEC = math.pi / 648000.0
J2000 = 2451545.0


@dataclass(frozen=True)
class AyanamshaDef:
    key: str
    name: str
    t0_jd_tt: float
    ayan_t0_deg: float  # mean ayanamsha at t0
    precession: str
    source: str


LAHIRI = AyanamshaDef(
    key="lahiri",
    name="Lahiri (Chitrapaksha), Calendar Reform Committee 1956",
    t0_jd_tt=2435553.5,
    ayan_t0_deg=23.250182778 - 0.004658035,
    precession="IAU 1976 (Lieske et al. 1977)",
    source="Swiss Ephemeris sweph.h ayanamsa[1]; CRC 1956; Indian Astronomical Ephemeris 1989 p.556",
)

REGISTRY: dict[str, AyanamshaDef] = {LAHIRI.key: LAHIRI}
PLANNED = ("raman", "krishnamurti", "fagan_bradley", "true_chitra")


def get_definition(key: str) -> AyanamshaDef:
    try:
        return REGISTRY[key.lower()]
    except KeyError:
        hint = " (planned, not yet implemented)" if key.lower() in PLANNED else ""
        raise ValueError(f"unknown ayanamsha '{key}'{hint}; available: {sorted(REGISTRY)}") from None


def _iau1976_angles(t_from_j2000_cy: float, dt_cy: float) -> tuple[float, float, float]:
    """IAU 1976 precession angles (zeta, z, theta) in radians from epoch T to T+t.

    T, t in Julian centuries (36525 d) of TT. Lieske 1977; Explanatory Supplement (1992) 3.211.
    """
    T, t = t_from_j2000_cy, dt_cy
    zeta = ((2306.2181 + 1.39656 * T - 0.000139 * T * T) * t
            + (0.30188 - 0.000344 * T) * t * t + 0.017998 * t ** 3)
    z = ((2306.2181 + 1.39656 * T - 0.000139 * T * T) * t
         + (1.09468 + 0.000066 * T) * t * t + 0.018203 * t ** 3)
    theta = ((2004.3109 - 0.85330 * T - 0.000217 * T * T) * t
             - (0.42665 + 0.000217 * T) * t * t - 0.041833 * t ** 3)
    return zeta * ARCSEC, z * ARCSEC, theta * ARCSEC


def _precession_matrix(t_from_cy: float, dt_cy: float) -> np.ndarray:
    """Rotation taking mean equatorial vectors of epoch (T) to epoch (T+t)."""
    zeta, z, theta = _iau1976_angles(t_from_cy, dt_cy)

    def rz(a):
        c, s = math.cos(a), math.sin(a)
        return np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])

    def ry(a):
        c, s = math.cos(a), math.sin(a)
        return np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])

    return rz(-z) @ ry(theta) @ rz(-zeta)


def _mean_obliquity_iau1976(t_cy: float) -> float:
    """Mean obliquity, IAU 1976 (Lieske), radians. T in Julian centuries from J2000."""
    return (84381.448 - 46.8150 * t_cy - 0.00059 * t_cy ** 2 + 0.001813 * t_cy ** 3) * ARCSEC


def mean_ayanamsha(defn: AyanamshaDef, jd_tt: float) -> float:
    """Mean ayanamsha in degrees at `jd_tt` (nutation excluded)."""
    t_date = (jd_tt - J2000) / 36525.0
    t0 = (defn.t0_jd_tt - J2000) / 36525.0
    v = np.array([1.0, 0.0, 0.0])  # mean vernal point of date, mean equatorial of date
    # date -> J2000 -> t0
    v = _precession_matrix(t_date, -t_date) @ v
    v = _precession_matrix(0.0, t0) @ v
    eps0 = _mean_obliquity_iau1976(t0)
    # equatorial -> ecliptic of t0 (rotate about x by +eps)
    y = v[1] * math.cos(eps0) + v[2] * math.sin(eps0)
    lon = math.atan2(y, v[0])
    return defn.ayan_t0_deg - math.degrees(lon)


def nutation_in_longitude_deg(jd_tt: float) -> float:
    """Nutation in longitude (IAU 2000A), degrees. Uses Skyfield's implementation."""
    from .timeutil import timescale

    t = timescale().tt_jd(jd_tt)
    dpsi, _ = nutationlib.iau2000a_radians(t)
    return math.degrees(float(dpsi))


def true_ayanamsha(defn: AyanamshaDef, jd_tt: float) -> float:
    """True ayanamsha (mean + nutation in longitude), degrees. Subtract from apparent
    tropical longitude to get sidereal longitude."""
    return mean_ayanamsha(defn, jd_tt) + nutation_in_longitude_deg(jd_tt)
