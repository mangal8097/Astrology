"""Vimshottari dasha (120-year cycle, nakshatra-based).

Definition: the Moon's sidereal nakshatra lord starts the sequence
Ketu, Venus, Sun, Moon, Mars, Rahu, Jupiter, Saturn, Mercury (years 7,20,6,10,7,18,16,19,17).
Balance at birth = lord_years * (1 - fraction of the Moon's nakshatra already traversed).
Sub-periods at every level: duration = parent_duration * lord_years / 120, ordered cyclically
starting from the parent's own lord.
The length of a 'year' is a CONVENTION (365.25 d default; 360 d and the sidereal 365.25636 d are
also used by authors) and is an explicit parameter - results shift by days over a lifetime.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from ..astronomy.ephemeris import nakshatra_position
from . import constants as C

LEVELS = ("mahadasha", "antardasha", "pratyantardasha")


class DashaPeriod(BaseModel):
    model_config = ConfigDict(frozen=True)
    level: str
    lord: str
    start_jd: float
    end_jd: float


def nakshatra_lord(moon_sid_lon: float) -> str:
    return C.VIMSHOTTARI_ORDER[nakshatra_position(moon_sid_lon)[0] % 9]


def balance_fraction_remaining(moon_sid_lon: float) -> float:
    return 1.0 - nakshatra_position(moon_sid_lon)[2]


def _cycle_from(lord: str) -> list[str]:
    i = C.VIMSHOTTARI_ORDER.index(lord)
    return list(C.VIMSHOTTARI_ORDER[i:] + C.VIMSHOTTARI_ORDER[:i])


def sub_periods(parent_lord: str, start_jd: float, duration_days: float, level: str) -> list[DashaPeriod]:
    out, t = [], start_jd
    for lord in _cycle_from(parent_lord):
        d = duration_days * C.VIMSHOTTARI_YEARS[lord] / 120.0
        out.append(DashaPeriod(level=level, lord=lord, start_jd=t, end_jd=t + d))
        t += d
    return out


def mahadashas(moon_sid_lon: float, birth_jd: float, year_days: float = 365.25,
               n_cycles_years: float = 120.0) -> list[DashaPeriod]:
    """Mahadashas covering at least `n_cycles_years` after birth. The first one began before birth
    (its elapsed part is reported via start_jd < birth_jd)."""
    first = nakshatra_lord(moon_sid_lon)
    frac_left = balance_fraction_remaining(moon_sid_lon)
    first_full = C.VIMSHOTTARI_YEARS[first] * year_days
    start = birth_jd - first_full * (1.0 - frac_left)
    out, t, i = [], start, 0
    order = _cycle_from(first)
    while t < birth_jd + n_cycles_years * year_days:
        lord = order[i % 9]
        d = C.VIMSHOTTARI_YEARS[lord] * year_days
        out.append(DashaPeriod(level="mahadasha", lord=lord, start_jd=t, end_jd=t + d))
        t += d
        i += 1
    return out


def antardashas(md: DashaPeriod) -> list[DashaPeriod]:
    return sub_periods(md.lord, md.start_jd, md.end_jd - md.start_jd, "antardasha")


def pratyantardashas(ad: DashaPeriod) -> list[DashaPeriod]:
    return sub_periods(ad.lord, ad.start_jd, ad.end_jd - ad.start_jd, "pratyantardasha")


def active_periods(mds: list[DashaPeriod], jd: float) -> tuple[DashaPeriod, DashaPeriod, DashaPeriod]:
    """(mahadasha, antardasha, pratyantardasha) containing `jd`. Boundaries: start inclusive."""
    md = next((m for m in mds if m.start_jd <= jd < m.end_jd), None)
    if md is None:
        raise ValueError("jd outside the computed dasha span")
    ad = next(a for a in antardashas(md) if a.start_jd <= jd < a.end_jd)
    pd = next(p for p in pratyantardashas(ad) if p.start_jd <= jd < p.end_jd)
    return md, ad, pd
