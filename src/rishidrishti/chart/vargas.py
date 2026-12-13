"""Divisional charts (vargas), Parashari schemes.

Odd signs = Mesha, Mithuna, ... (rashi index even); even signs = rashi index odd.
All functions map a sidereal longitude to a rashi index 0..11.

D9 identity used: navamsha sign = (rashi*9 + part) mod 12, part = 0..8. This is equivalent to the
traditional rule "movable signs start from themselves, fixed from the 9th, dual from the 5th".
SOURCE STATUS: schemes are standard Parashari practice; verse citations pending (Phase 3).
Other schemes (D16, D20, D24, D27, D30, D40, D45, D60) are PLANNED, not implemented.
"""
from __future__ import annotations

import math
from collections.abc import Callable

_EPS = 1e-9  # ~3.6 microarcsec: stops float noise at exact part boundaries (e.g. 10/3 deg)


def _part(deg_in_sign: float, n: int) -> int:
    return min(n - 1, math.floor(deg_in_sign * n / 30.0 + _EPS))


def _split(lon: float) -> tuple[int, float]:
    lon %= 360.0
    r = int(lon // 30)
    return r, lon - 30 * r


def _is_odd_sign(r: int) -> bool:
    return r % 2 == 0


def d1(lon: float) -> int:
    return _split(lon)[0]


def d2_hora(lon: float) -> int:
    """Parashari hora: odd signs 0-15 Sun's (Simha), 15-30 Moon's (Karka); even signs reversed."""
    r, deg = _split(lon)
    first = deg < 15.0
    sun_hora = first if _is_odd_sign(r) else not first
    return 4 if sun_hora else 3


def d3_drekkana(lon: float) -> int:
    r, deg = _split(lon)
    return (r + (0, 4, 8)[_part(deg, 3)]) % 12


def d4_chaturthamsha(lon: float) -> int:
    r, deg = _split(lon)
    return (r + 3 * _part(deg, 4)) % 12


def d7_saptamsha(lon: float) -> int:
    r, deg = _split(lon)
    start = r if _is_odd_sign(r) else (r + 6) % 12
    return (start + _part(deg, 7)) % 12


def d9_navamsha(lon: float) -> int:
    r, deg = _split(lon)
    return (r * 9 + _part(deg, 9)) % 12


def d10_dashamsha(lon: float) -> int:
    r, deg = _split(lon)
    start = r if _is_odd_sign(r) else (r + 8) % 12
    return (start + _part(deg, 10)) % 12


def d12_dwadashamsha(lon: float) -> int:
    r, deg = _split(lon)
    return (r + _part(deg, 12)) % 12


VARGAS: dict[str, Callable[[float], int]] = {
    "D1": d1, "D2": d2_hora, "D3": d3_drekkana, "D4": d4_chaturthamsha,
    "D7": d7_saptamsha, "D9": d9_navamsha, "D10": d10_dashamsha, "D12": d12_dwadashamsha,
}
PLANNED_VARGAS = ("D16", "D20", "D24", "D27", "D30", "D40", "D45", "D60")


def varga_rashi(name: str, lon: float) -> int:
    try:
        return VARGAS[name](lon)
    except KeyError:
        hint = " (planned, not implemented)" if name in PLANNED_VARGAS else ""
        raise ValueError(f"unknown varga '{name}'{hint}; available: {sorted(VARGAS)}") from None
