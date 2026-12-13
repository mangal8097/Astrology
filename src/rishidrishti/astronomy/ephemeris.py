"""Deterministic planetary positions from the JPL DE440s ephemeris via Skyfield.

No LLM is involved in any number produced here. Validated against NASA/JPL Horizons
(apparent ecliptic longitude of date) to <= 0.1 arcsec at six epochs 1950-2024
(see tests/test_ephemeris_vs_horizons.py).

Conventions
-----------
* Tropical longitude: apparent (light-time, deflection, aberration), ecliptic and equinox of date
  (true, i.e. includes nutation) - same quantity as Horizons quantity 31.
* Sidereal longitude: tropical - true ayanamsha (see ayanamsha.py).
* Mercury..Saturn use system barycenters (DE440s ships no planet-centre segments for them);
  offset from planet centre is << 0.01 arcsec for these bodies.
* Rahu/Ketu: 'mean' (Meeus ch.47 mean ascending node, the default) or 'true' (instantaneous
  osculating node of the Moon's geocentric orbit from DE440s state vectors, in the true ecliptic of
  date; validated against Horizons - see tests/test_true_node_vs_horizons.py).
* Uranus/Neptune/Pluto are not used in classical Jyotisha and are not provided.
"""
from __future__ import annotations

import hashlib
import math
import os
from functools import lru_cache
from pathlib import Path

import numpy as np
from skyfield.api import Loader
from skyfield.framelib import ecliptic_frame, ecliptic_J2000_frame

from . import ayanamsha as aya
from .models import BodyPosition, EphemerisInfo
from .timeutil import timescale

DEFAULT_KERNEL = Path(__file__).resolve().parents[3] / "data" / "ephemeris" / "de440s.bsp"

_KERNEL_KEYS = {
    "sun": "sun",
    "moon": "moon",
    "mercury": "mercury barycenter",
    "venus": "venus barycenter",
    "mars": "mars barycenter",
    "jupiter": "jupiter barycenter",
    "saturn": "saturn barycenter",
}
CLASSICAL_BODIES = tuple(_KERNEL_KEYS)  # navagraha minus nodes
NAKSHATRA_SPAN = 360.0 / 27.0
PADA_SPAN = NAKSHATRA_SPAN / 4.0
_BOUNDARY_EPS = 1e-9  # degrees (~3.6 microarcsec); keeps exact boundaries on the upper side


def nakshatra_position(lon: float) -> tuple[int, int, float]:
    """(nakshatra index 0..26, pada 1..4, fraction of the nakshatra traversed 0..1).

    Plain `lon // (360/27)` is WRONG at 9 of the 27 exact boundaries (e.g. 120.0 gives 8.0)
    because 360/27 is not exactly representable. We work in pada units (360/108 = 10/3 deg)
    via multiplication and add a tiny epsilon so an exact boundary lands in the later segment.
    """
    lon = lon % 360.0
    padas = (lon + _BOUNDARY_EPS) * 108.0 / 360.0
    idx = min(int(padas), 107)
    nak = idx // 4
    frac = min(1.0, max(0.0, (padas - 4 * nak) / 4.0))
    return nak, idx % 4 + 1, frac


def nakshatra_index(lon: float) -> int:
    return nakshatra_position(lon)[0]


def kernel_path() -> Path:
    return Path(os.environ.get("RISHIDRISHTI_EPHEMERIS", DEFAULT_KERNEL))


@lru_cache(maxsize=1)
def _eph():
    p = kernel_path()
    if not p.exists():
        raise FileNotFoundError(
            f"Ephemeris kernel not found at {p}. Download de440s.bsp from "
            "https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/ and set "
            "RISHIDRISHTI_EPHEMERIS or place it in data/ephemeris/."
        )
    return Loader(str(p.parent), verbose=False)(p.name)


@lru_cache(maxsize=1)
def _sha256() -> str:
    h = hashlib.sha256()
    with open(kernel_path(), "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ephemeris_info() -> EphemerisInfo:
    return EphemerisInfo(
        name="JPL DE440s (via Skyfield)",
        version_note="DE440 (Park et al. 2021), short-span 1849-2150 kernel",
        kernel_file=kernel_path().name,
        kernel_sha256=_sha256(),
        coverage="1849-12-26 to 2150-01-22 (TDB)",
        licence="NASA/JPL ephemerides are public domain; Skyfield is MIT.",
    )


def norm360(x: float) -> float:
    return x % 360.0


def signed_diff(a: float, b: float) -> float:
    """Smallest signed angular difference a-b in (-180,180]."""
    d = (a - b + 180.0) % 360.0 - 180.0
    return 180.0 if d == -180.0 else d


def _apparent_ecliptic(key: str, t):
    earth = _eph()["earth"]
    app = earth.at(t).observe(_eph()[key]).apparent()
    lat, lon, dist = app.ecliptic_latlon(epoch=t)
    return lon.degrees, lat.degrees, dist.au, app


def _lon_speed(key: str, jd_ut: float, h: float = 0.05) -> float:
    """Central-difference apparent longitude rate, degrees/day."""
    ts = timescale()
    a = _apparent_ecliptic(key, ts.ut1_jd(jd_ut - h))[0]
    b = _apparent_ecliptic(key, ts.ut1_jd(jd_ut + h))[0]
    return signed_diff(b, a) / (2 * h)


def mean_node_longitude(jd_tt: float) -> float:
    """Mean longitude of the Moon's mean ascending node, degrees (Meeus, Astronomical
    Algorithms 2e, eq. 47.7), referred to the mean equinox of date."""
    T = (jd_tt - 2451545.0) / 36525.0
    return norm360(125.0445479 - 1934.1362891 * T + 0.0020754 * T**2
                   + T**3 / 467441.0 - T**4 / 60616000.0)


def _moon_node(t, frame) -> float:
    """Longitude (deg, 0-360) of the ascending node of the Moon's osculating geocentric orbit,
    measured in `frame`. Geometric: the DE440s Moon state without light-time or aberration.
    Node direction = z x h with h = r x v, i.e. (-h_y, h_x) in the frame's x-y plane."""
    # (moon - earth).at(t) is the exact geometric vector. observe() would apply light-time, which
    # shifts the node by up to ~20" because the 5-degree inclination amplifies direction errors ~11x.
    pos = (_eph()["moon"] - _eph()["earth"]).at(t)
    r = np.array(pos.frame_xyz(frame).au)
    v = np.array(pos.frame_xyz_and_velocity(frame)[1].au_per_d)
    h = np.cross(r, v)
    return norm360(math.degrees(math.atan2(h[0], -h[1])))


def _moon_node_j2000_ecliptic(t) -> float:
    """Osculating node on the ecliptic of J2000. This is the quantity JPL Horizons reports as 'OM'
    for the Moon, so it is the one tested directly (tests/test_true_node_vs_horizons.py)."""
    return _moon_node(t, ecliptic_J2000_frame)


def true_node_longitude(jd_ut: float) -> float:
    """Osculating ascending node of the Moon's geocentric orbit, tropical longitude (deg), in
    Skyfield's true ecliptic and equinox of date (so precession and nutation in longitude are
    already included; nothing is added afterwards).

    Not a 'true node' in the sense of any particular published table: it is the instantaneous,
    geometric osculating node, which swings by roughly +-1.5 deg around the mean node. Software
    differs in how it defines and smooths this. Validated against Horizons only through the
    J2000-frame element plus an independent rotation (see the test); no Swiss Ephemeris comparison.
    """
    return _moon_node(timescale().ut1_jd(jd_ut), ecliptic_frame)


def _true_node_with_speed(jd_ut: float, h: float = 0.05) -> tuple[float, float]:
    a = true_node_longitude(jd_ut - h)
    b = true_node_longitude(jd_ut + h)
    return true_node_longitude(jd_ut), signed_diff(b, a) / (2 * h)


def _classify(sid_lon: float | None):
    if sid_lon is None:
        return None, None, None, None
    rashi = int(sid_lon // 30)
    nak, pada, _ = nakshatra_position(sid_lon)
    return rashi, sid_lon - 30 * rashi, nak, pada


def compute_body(name: str, jd_ut: float, ayanamsha_key: str | None = "lahiri",
                 node_type: str = "mean") -> BodyPosition:
    ts = timescale()
    t = ts.ut1_jd(jd_ut)
    ay = None
    if ayanamsha_key:
        ay = aya.true_ayanamsha(aya.get_definition(ayanamsha_key), float(t.tt))

    if name in _KERNEL_KEYS:
        lon, lat, dist, app = _apparent_ecliptic(_KERNEL_KEYS[name], t)
        _, dec, _ = app.radec(epoch=t)
        speed = _lon_speed(_KERNEL_KEYS[name], jd_ut)
        decl = dec.degrees
        retro = speed < 0
    elif name in ("rahu", "ketu"):
        if node_type == "mean":
            jt = float(t.tt)
            rahu = norm360(mean_node_longitude(jt) + aya.nutation_in_longitude_deg(jt))
            sp = signed_diff(mean_node_longitude(jt + 0.05), mean_node_longitude(jt - 0.05)) / 0.1
        elif node_type == "true":
            rahu, sp = _true_node_with_speed(jd_ut)
        else:
            raise ValueError("node_type must be 'mean' or 'true'")
        lon = rahu if name == "rahu" else norm360(rahu + 180.0)
        lat, dist, decl, speed, retro = 0.0, None, None, sp, sp < 0
    else:
        raise ValueError(f"unknown body '{name}'")

    sid = norm360(lon - ay) if ay is not None else None
    rashi, deg, nak, pada = _classify(sid)
    return BodyPosition(
        name=name, tropical_lon=lon, sidereal_lon=sid, lat=lat, declination=decl,
        lon_speed_deg_per_day=speed, retrograde=bool(retro), distance_au=dist,
        rashi_index=rashi, degree_in_rashi=deg, nakshatra_index=nak, nakshatra_pada=pada,
    )


GRAHAS = CLASSICAL_BODIES + ("rahu", "ketu")


def compute_all(jd_ut: float, ayanamsha_key: str | None = "lahiri",
                node_type: str = "mean") -> dict[str, BodyPosition]:
    return {n: compute_body(n, jd_ut, ayanamsha_key, node_type) for n in GRAHAS}
