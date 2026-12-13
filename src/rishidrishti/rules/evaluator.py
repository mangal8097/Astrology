"""Deterministic rule evaluation with a full reasoning trace.

`ChartFacts` is a flat, chart-derived view (so rules never touch ephemeris code). Evaluation
returns a tree of `TraceNode`s - every sub-condition and its observed values - so the
reasoning chain can be shown (Mode G) and audited.

A rule 'firing' means only: its preconditions hold in this chart. It is NOT a prediction.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict

from ..chart import constants as C
from ..chart import dasha as D
from ..chart import drishti
from ..chart.builder import Chart
from . import schema as S


@dataclass
class ChartFacts:
    lagna_rashi: int
    rashi: dict[str, int]
    dignity: dict[str, str]
    retrograde: dict[str, bool]
    combust: dict[str, bool]
    active_dasha: dict[str, str] = field(default_factory=dict)  # level -> lord (optional)
    moon_waxing: bool | None = None  # None = unknown -> phase-dependent conditions are undecidable

    @classmethod
    def from_chart(cls, chart: Chart, at_jd: float | None = None) -> ChartFacts:
        pl = chart.planets
        dasha_map: dict[str, str] = {}
        if at_jd is not None:
            md, ad, pd = D.active_periods(chart.mahadashas, at_jd)
            dasha_map = {"mahadasha": md.lord, "antardasha": ad.lord, "pratyantardasha": pd.lord}
        return cls(
            lagna_rashi=chart.lagna_rashi,
            rashi={n: p.position.rashi_index for n, p in pl.items()},
            dignity={n: p.dignity for n, p in pl.items()},
            retrograde={n: p.position.retrograde for n, p in pl.items()},
            combust={n: p.combust for n, p in pl.items()},
            active_dasha=dasha_map,
            moon_waxing=(pl["moon"].position.sidereal_lon - pl["sun"].position.sidereal_lon) % 360.0 < 180.0,
        )

    def house_of(self, planet: str, relative_to: str = "lagna") -> int:
        base = self.lagna_rashi if relative_to == "lagna" else self.rashi[relative_to]
        return (self.rashi[planet] - base) % 12 + 1

    def lord_of_house(self, house: int, relative_to: str = "lagna") -> str:
        base = self.lagna_rashi if relative_to == "lagna" else self.rashi[relative_to]
        return C.RASHI_LORD[(base + house - 1) % 12]


class TraceNode(BaseModel):
    model_config = ConfigDict(frozen=True)
    op: str
    result: bool | None  # None = could not be evaluated (missing data)
    detail: str
    children: list[TraceNode] = []


def _check_planet(p: str) -> None:
    if p not in C.NINE:
        raise ValueError(f"unknown planet '{p}'")


_FIXED_MALEFICS = ("sun", "mars", "saturn", "rahu", "ketu")


def _influences(f: ChartFacts, subject: str, other: str) -> bool:
    """`other` shares `subject`'s sign, or aspects it (Parashari graha drishti, nodes excluded)."""
    if f.rashi[other] == f.rashi[subject]:
        return True
    house_from_other = (f.rashi[subject] - f.rashi[other]) % 12 + 1
    return house_from_other in drishti.graha_drishti_houses(other)


def _benefic_set(f: ChartFacts, subject: str, moon_waxing: bool) -> set[str]:
    """Benefics for judging `subject`, following the BPHS ch. 3 statement as printed in the OCR:
    Sun, Saturn, Mars, waning Moon, Rahu, Ketu are malefic; the rest benefic; Mercury is malefic
    if it joins a malefic; a waning Moon turns benefic if joined/aspected by a benefic.
    Project conventions (the text is silent): 'joins' = same sign; the subject itself never counts
    as its own benefic (this also breaks the circularity of a Moon made benefic only by the subject).
    """
    mercury_clean = not any(f.rashi[m] == f.rashi["mercury"] for m in _FIXED_MALEFICS)
    firm = {p for p, ok in (("venus", True), ("jupiter", True), ("mercury", mercury_clean)) if ok}
    firm.discard(subject)
    moon_benefic = moon_waxing or any(_influences(f, "moon", b) for b in firm)
    return firm | ({"moon"} if moon_benefic and subject != "moon" else set())


def _benefic_influence(cond: S.BeneficInfluence, f: ChartFacts) -> TraceNode:
    _check_planet(cond.planet)
    phases = (True, False) if f.moon_waxing is None else (f.moon_waxing,)
    outcomes: dict[bool, list[str]] = {}
    for w in phases:
        outcomes[w] = sorted(b for b in _benefic_set(f, cond.planet, w) if _influences(f, cond.planet, b))
    verdicts = {bool(v) for v in outcomes.values()}
    if len(verdicts) > 1:
        return TraceNode(op=cond.op, result=None,
                         detail=f"{cond.planet}: outcome depends on Moon's phase, which was not supplied")
    found = outcomes[phases[0]]
    return TraceNode(op=cond.op, result=bool(found),
                     detail=f"{cond.planet} joined or aspected by benefic(s): {found or 'none'} "
                            f"(Moon waxing={f.moon_waxing})")


def evaluate(cond: S.Condition, f: ChartFacts) -> TraceNode:
    if isinstance(cond, S.PlanetInHouse):
        _check_planet(cond.planet)
        h = f.house_of(cond.planet, cond.relative_to)
        return TraceNode(op=cond.op, result=h in cond.houses,
                         detail=f"{cond.planet} is in house {h} from {cond.relative_to}; "
                                f"required {sorted(cond.houses)}")
    if isinstance(cond, S.PlanetInRashi):
        _check_planet(cond.planet)
        r = f.rashi[cond.planet]
        return TraceNode(op=cond.op, result=r in cond.rashis,
                         detail=f"{cond.planet} in rashi {r}; required {sorted(cond.rashis)}")
    if isinstance(cond, S.PlanetDignity):
        _check_planet(cond.planet)
        d = f.dignity[cond.planet]
        return TraceNode(op=cond.op, result=d in cond.dignities,
                         detail=f"{cond.planet} dignity '{d}'; required one of {cond.dignities}")
    if isinstance(cond, S.Conjunction):
        for p in cond.planets:
            _check_planet(p)
        rs = {p: f.rashi[p] for p in cond.planets}
        return TraceNode(op=cond.op, result=len(set(rs.values())) == 1,
                         detail=f"rashis {rs} (same-sign conjunction)")
    if isinstance(cond, S.Retrograde):
        _check_planet(cond.planet)
        v = f.retrograde[cond.planet]
        return TraceNode(op=cond.op, result=v == cond.value,
                         detail=f"{cond.planet} retrograde={v}; required {cond.value}")
    if isinstance(cond, S.Combust):
        _check_planet(cond.planet)
        v = f.combust[cond.planet]
        return TraceNode(op=cond.op, result=v == cond.value,
                         detail=f"{cond.planet} combust={v}; required {cond.value}")
    if isinstance(cond, S.LordOfHouseInHouses):
        lord = f.lord_of_house(cond.house, cond.relative_to)
        h = f.house_of(lord, cond.relative_to)
        return TraceNode(op=cond.op, result=h in cond.in_houses,
                         detail=f"lord of house {cond.house} from {cond.relative_to} is {lord}, "
                                f"in house {h}; required {sorted(cond.in_houses)}")
    if isinstance(cond, S.NoPlanetsInHouses):
        occ = [p for p in f.rashi if p not in cond.exclude and p != cond.relative_to
               and f.house_of(p, cond.relative_to) in cond.houses]
        return TraceNode(op=cond.op, result=not occ,
                         detail=f"occupants of houses {sorted(cond.houses)} from "
                                f"{cond.relative_to} (excl. {cond.exclude}): {occ or 'none'}")
    if isinstance(cond, S.BeneficInfluence):
        return _benefic_influence(cond, f)
    if isinstance(cond, S.DashaLord):
        cur = f.active_dasha.get(cond.level)
        if cur is None:
            return TraceNode(op=cond.op, result=None,
                             detail=f"no {cond.level} supplied (evaluate with at_jd to use dashas)")
        return TraceNode(op=cond.op, result=cur in cond.planets,
                         detail=f"{cond.level} lord is {cur}; required {cond.planets}")
    if isinstance(cond, S.All):
        kids = [evaluate(c, f) for c in cond.conditions]
        if any(k.result is False for k in kids):
            res: bool | None = False
        elif any(k.result is None for k in kids):
            res = None
        else:
            res = True
        return TraceNode(op="all", result=res, detail=f"{len(kids)} conditions", children=kids)
    if isinstance(cond, S.Any):
        kids = [evaluate(c, f) for c in cond.conditions]
        if any(k.result is True for k in kids):
            res = True
        elif any(k.result is None for k in kids):
            res = None
        else:
            res = False
        return TraceNode(op="any", result=res, detail=f"{len(kids)} alternatives", children=kids)
    if isinstance(cond, S.Not):
        k = evaluate(cond.condition, f)
        return TraceNode(op="not", result=None if k.result is None else not k.result,
                         detail="negation", children=[k])
    raise TypeError(f"unsupported condition {type(cond).__name__}")


class RuleResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    rule_id: str
    rule_version: int
    fired: bool | None  # None = undecidable with supplied data
    trace: TraceNode
    triggered_exceptions: list[str]
    undecidable_exceptions: list[str] = []


def evaluate_rule(rule: S.Rule, f: ChartFacts) -> RuleResult:
    trace = evaluate(rule.preconditions, f)
    fired = trace.result
    triggered, undecidable = [], []
    if fired:
        for ex in rule.exceptions:
            r = evaluate(ex.condition, f).result
            if r:
                triggered.append(ex.description)
            elif r is None:
                undecidable.append(ex.description)
    return RuleResult(rule_id=rule.id, rule_version=rule.version, fired=fired, trace=trace,
                      triggered_exceptions=triggered, undecidable_exceptions=undecidable)
