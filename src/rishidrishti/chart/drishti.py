"""Aspects (drishti): Parashari graha drishti and Jaimini rashi drishti.

Graha drishti (by house counted from the aspecting graha, 1 = its own sign): all grahas 7th;
Mars additionally 4th, 8th; Jupiter 5th, 9th; Saturn 3rd, 10th. Full-strength aspects only;
graded (1/4, 1/2, 3/4) aspect strengths are PLANNED. Nodes: school-dependent -> default none.
Rashi drishti (Jaimini): movable signs aspect fixed signs except the adjacent one; fixed signs
aspect movable except the adjacent one; dual signs aspect the other dual signs.
"""
from __future__ import annotations

from . import constants as C

SPECIAL = {"mars": (4, 8), "jupiter": (5, 9), "saturn": (3, 10)}


def graha_drishti_houses(planet: str, node_drishti: str = "none") -> tuple[int, ...]:
    if planet in ("rahu", "ketu"):
        return (5, 7, 9) if node_drishti == "5_7_9" else (7,) if node_drishti == "7" else ()
    return tuple(sorted({7, *SPECIAL.get(planet, ())}))


def graha_aspects(rashis: dict[str, int], node_drishti: str = "none") -> dict[str, list[str]]:
    """Map aspecting graha -> grahas in the signs it aspects (excluding itself)."""
    out: dict[str, list[str]] = {}
    for p, r in rashis.items():
        targets = {(r + h - 1) % 12 for h in graha_drishti_houses(p, node_drishti)}
        out[p] = sorted(q for q, rq in rashis.items() if q != p and rq in targets)
    return out


def rashi_drishti_signs(r: int) -> tuple[int, ...]:
    if r in C.MOVABLE:
        return tuple(s for s in C.FIXED if s != (r + 1) % 12)
    if r in C.FIXED:
        return tuple(s for s in C.MOVABLE if s != (r - 1) % 12)
    return tuple(s for s in C.DUAL if s != r)


def rashi_aspects(rashis: dict[str, int]) -> dict[str, list[str]]:
    return {p: sorted(q for q, rq in rashis.items() if q != p and rq in rashi_drishti_signs(r))
            for p, r in rashis.items()}
