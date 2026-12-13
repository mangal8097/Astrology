"""Transit calculations: positions on a date, sign ingresses, and stations.

All numbers come from the deterministic ephemeris. Ingress/station times are found by coarse
sampling then bisection on the (sidereal) longitude / longitude-speed, to ~1 minute.
Mean-node Rahu/Ketu are used for transits (continuous, always retrograde; true node jitters).
"""
from __future__ import annotations

from dataclasses import dataclass

from ..astronomy import ephemeris as eph
from ..astronomy.timeutil import timescale
from ..chart import constants as C

TRANSIT_BODIES = (*eph.CLASSICAL_BODIES, "rahu", "ketu")
# Sampling step (days) small enough that a body cannot cross a whole sign between samples.
_STEP = {"moon": 0.5, "sun": 5.0, "mercury": 3.0, "venus": 5.0, "mars": 10.0,
         "jupiter": 20.0, "saturn": 20.0, "rahu": 20.0, "ketu": 20.0}


@dataclass(frozen=True)
class Ingress:
    body: str
    jd_ut: float
    from_rashi: int
    to_rashi: int
    retrograde_motion: bool


@dataclass(frozen=True)
class Station:
    body: str
    jd_ut: float
    becomes: str  # 'retrograde' | 'direct'
    rashi: int


def _sid(body: str, jd: float, ayanamsha: str, node: str = "mean") -> float:
    return eph.compute_body(body, jd, ayanamsha, node).sidereal_lon


def rashi_at(body: str, jd: float, ayanamsha: str = "lahiri") -> int:
    return int(_sid(body, jd, ayanamsha) // 30)


def transit_rashis(jd: float, ayanamsha: str = "lahiri") -> dict[str, int]:
    return {b: rashi_at(b, jd, ayanamsha) for b in TRANSIT_BODIES}


def _bisect(f, lo: float, hi: float, tol_days: float = 1.0 / 1440.0) -> float:
    """First time in [lo,hi] where predicate f flips False->True (f(lo) False, f(hi) True)."""
    while hi - lo > tol_days:
        mid = 0.5 * (lo + hi)
        if f(mid):
            hi = mid
        else:
            lo = mid
    return hi


def ingresses(body: str, jd_start: float, jd_end: float, ayanamsha: str = "lahiri") -> list[Ingress]:
    step = _STEP[body]
    out: list[Ingress] = []
    t = jd_start
    prev = rashi_at(body, t, ayanamsha)
    while t < jd_end:
        nt = min(t + step, jd_end)
        cur = rashi_at(body, nt, ayanamsha)
        if cur != prev:
            # a single step crosses at most one boundary by construction of _STEP
            hi_r = cur
            when = _bisect(lambda x, r=hi_r: rashi_at(body, x, ayanamsha) == r, t, nt)
            fwd = (cur - prev) % 12 == 1
            out.append(Ingress(body, when, prev, cur, retrograde_motion=not fwd))
            prev = cur
        t = nt
    return out


def stations(body: str, jd_start: float, jd_end: float, ayanamsha: str = "lahiri") -> list[Station]:
    if body in ("sun", "moon", "rahu", "ketu"):
        return []  # no stations (mean nodes are monotonic retrograde)
    step = max(1.0, _STEP[body] / 4)
    out: list[Station] = []
    t = jd_start
    prev = eph.compute_body(body, t, ayanamsha).retrograde
    while t < jd_end:
        nt = min(t + step, jd_end)
        cur = eph.compute_body(body, nt, ayanamsha).retrograde
        if cur != prev:
            when = _bisect(lambda x, c=cur: eph.compute_body(body, x, ayanamsha).retrograde == c, t, nt)
            out.append(Station(body, when, "retrograde" if cur else "direct", rashi_at(body, when, ayanamsha)))
            prev = cur
        t = nt
    return out


def jd_to_date(jd_ut: float) -> str:
    return timescale().ut1_jd(jd_ut).utc_strftime("%Y-%m-%d %H:%M UTC")


# ----------------------------------------------------------------- relation to natal chart
@dataclass(frozen=True)
class TransitContact:
    transit_body: str
    transit_rashi: int
    house_from_lagna: int
    house_from_moon: int
    over_natal: tuple[str, ...]  # natal planets in the same sign


def natal_contacts(jd: float, natal_lagna: int, natal_rashis: dict[str, int],
                   ayanamsha: str = "lahiri", bodies: tuple[str, ...] | None = None) -> list[TransitContact]:
    moon = natal_rashis["moon"]
    out = []
    for b in bodies or TRANSIT_BODIES:
        r = rashi_at(b, jd, ayanamsha)
        out.append(TransitContact(
            transit_body=b, transit_rashi=r, house_from_lagna=(r - natal_lagna) % 12 + 1,
            house_from_moon=(r - moon) % 12 + 1,
            over_natal=tuple(sorted(p for p, pr in natal_rashis.items() if pr == r))))
    return out


SATURN_SADE_SATI_HOUSES = (12, 1, 2)  # Saturn in 12th, 1st, 2nd sign from natal Moon


def sade_sati_active(jd: float, natal_moon_rashi: int, ayanamsha: str = "lahiri") -> bool:
    """Saturn in the 12th, 1st or 2nd sign from the natal Moon (definition varies by author)."""
    return ((rashi_at("saturn", jd, ayanamsha) - natal_moon_rashi) % 12 + 1) in SATURN_SADE_SATI_HOUSES


def lords_of_houses(natal_lagna: int) -> dict[int, str]:
    return {h: C.RASHI_LORD[(natal_lagna + h - 1) % 12] for h in range(1, 13)}
