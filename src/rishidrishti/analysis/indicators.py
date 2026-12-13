"""A FIXED, pre-declared indicator set per event category.

Why fixed: choosing indicators after seeing the events is the main route to confirmation bias.
These definitions are written once (version-controlled) and applied identically to every event
and to every control date. Changing them creates a new `INDICATOR_SET_VERSION`.

Houses are counted from the natal lagna (whole-sign). The category -> house mapping below is a
CONVENTION drawn from commonly repeated significations (karakas); it is not verified against a
specific text and is flagged as such. Each indicator is a plain boolean fact on a given date.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..chart import dasha as D
from ..chart.builder import Chart
from . import transits as T

INDICATOR_SET_VERSION = "1.0"
SOURCE_STATUS = "UNVERIFIED_CONVENTION"

# category -> (relevant houses from lagna, natural significators)
CATEGORY_SIGNIFICATION: dict[str, tuple[tuple[int, ...], tuple[str, ...]]] = {
    "education": ((4, 5, 9), ("mercury", "jupiter")),
    "employment_change": ((6, 10, 11), ("saturn", "sun")),
    "promotion": ((6, 10, 11), ("sun", "saturn", "jupiter")),
    "business_launch": ((7, 10, 11), ("mercury",)),
    "business_closure": ((8, 12), ("saturn",)),
    "marriage_or_relationship": ((2, 7, 11), ("venus", "jupiter")),
    "relocation": ((4, 12), ("moon", "rahu")),
    "travel": ((3, 9, 12), ("rahu", "moon")),
    "property": ((4, 11), ("mars", "venus")),
    "financial_gain": ((2, 11), ("jupiter", "venus")),
    "financial_loss": ((6, 8, 12), ("saturn", "rahu")),
    "achievement": ((1, 5, 9, 10, 11), ("sun", "jupiter")),
    "setback": ((6, 8, 12), ("saturn", "mars", "rahu")),
    "other": ((), ()),
}


@dataclass(frozen=True)
class Indicator:
    key: str
    description: str
    value: bool


def _house_lords(chart: Chart, houses: tuple[int, ...]) -> set[str]:
    lords = T.lords_of_houses(chart.lagna_rashi)
    return {lords[h] for h in houses}


def indicators_on(chart: Chart, category: str, jd: float, ayanamsha: str = "lahiri") -> list[Indicator]:
    """Evaluate the fixed indicator set for `category` on Julian date `jd` (UT)."""
    if category not in CATEGORY_SIGNIFICATION:
        raise ValueError(f"unknown category '{category}'")
    houses, karakas = CATEGORY_SIGNIFICATION[category]
    if not houses:
        return []
    md, ad, _ = D.active_periods(chart.mahadashas, jd)
    house_lords = _house_lords(chart, houses)
    relevant = house_lords | set(karakas)

    out = [
        Indicator("md_lord_relevant", f"Mahadasha lord ({md.lord}) rules a relevant house "
                  f"{list(houses)} or is a natural significator {list(karakas)}", md.lord in relevant),
        Indicator("ad_lord_relevant", f"Antardasha lord ({ad.lord}) rules a relevant house or is a "
                  "natural significator", ad.lord in relevant),
    ]
    # NOTE (v1.0 review): a 'both relevant' indicator was removed - it is the AND of the two
    # above, so it double-counted them and inflated scores without adding information.
    natal = {n: p.position.rashi_index for n, p in chart.planets.items()}
    contacts = {c.transit_body: c for c in T.natal_contacts(jd, chart.lagna_rashi, natal, ayanamsha,
                                                           bodies=("jupiter", "saturn"))}
    jh = contacts["jupiter"].house_from_lagna
    sh = contacts["saturn"].house_from_lagna
    out.append(Indicator("jupiter_transits_relevant_house",
                         f"Transit Jupiter in house {jh} from lagna (relevant: {list(houses)})", jh in houses))
    out.append(Indicator("saturn_transits_relevant_house",
                         f"Transit Saturn in house {sh} from lagna (relevant: {list(houses)})", sh in houses))
    return out


def score(indicators: list[Indicator]) -> int:
    """Number of indicators true. Unweighted on purpose (no invented weights)."""
    return sum(i.value for i in indicators)
