"""Planetary dignity, relationships, combustion. Convention-labelled (see constants.py)."""
from __future__ import annotations

from . import constants as C


def natural_relation(planet: str, other: str) -> int:
    """+1 friend, 0 neutral, -1 enemy (naisargika)."""
    if other in C.NATURAL_FRIENDS[planet]:
        return 1
    if other in C.NATURAL_ENEMIES[planet]:
        return -1
    return 0


def temporal_relation(planet_rashi: int, other_rashi: int) -> int:
    """tatkalika: +1 friend if `other` is in 2,3,4,10,11,12 from `planet`, else -1."""
    house = (other_rashi - planet_rashi) % 12 + 1
    return 1 if house in (2, 3, 4, 10, 11, 12) else -1


COMPOUND_NAMES = {2: "great_friend", 1: "friend", 0: "neutral", -1: "enemy", -2: "great_enemy"}


def compound_relation(planet: str, planet_rashi: int, other: str, other_rashi: int) -> str:
    score = natural_relation(planet, other) + temporal_relation(planet_rashi, other_rashi)
    return COMPOUND_NAMES[score]


def dignity(planet: str, rashi: int, deg_in_rashi: float, natal_rashis: dict[str, int] | None = None,
            use_compound: bool = False) -> str:
    """Dignity of a graha in a sign. Order: exalted, debilitated, moolatrikona, own, then
    relationship with the sign lord. Nodes -> 'not_assigned' (schools disagree)."""
    if planet not in C.SEVEN:
        return "not_assigned"
    if rashi == C.EXALTATION[planet][0]:
        return "exalted"
    if rashi == C.DEBILITATION[planet][0]:
        return "debilitated"
    mt_r, lo, hi = C.MOOLATRIKONA[planet]
    if rashi == mt_r and lo <= deg_in_rashi < hi:
        return "moolatrikona"
    if rashi in C.OWN_SIGNS[planet]:
        return "own_sign"
    lord = C.RASHI_LORD[rashi]
    if use_compound and natal_rashis and lord in natal_rashis:
        return f"in_{compound_relation(planet, rashi, lord, natal_rashis[lord])}_sign"
    return f"in_{ {1: 'friend', 0: 'neutral', -1: 'enemy'}[natural_relation(planet, lord)] }_sign"


def is_combust(planet: str, sidereal_lon: float, sun_lon: float, retrograde: bool,
               orbs: dict[str, tuple[float, float]] | None = None) -> bool:
    orbs = orbs or C.DEFAULT_COMBUSTION_ORBS
    if planet not in orbs:
        return False
    direct, retro = orbs[planet]
    sep = abs((sidereal_lon - sun_lon + 180.0) % 360.0 - 180.0)
    return sep < (retro if retrograde else direct)
