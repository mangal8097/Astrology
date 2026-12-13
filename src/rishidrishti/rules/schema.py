"""Declarative, JSON-serialisable rule schema (no executable code in rules).

Conditions are a small typed DSL evaluated by `evaluator.py` against `ChartFacts`.
Houses are counted whole-sign, inclusive (1 = same sign as the reference).
"""
from __future__ import annotations

from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..astronomy.models import StatementLabel
from ..knowledge.models import Citation

Planet = str  # one of constants.NINE (validated in the evaluator)


class _C(BaseModel):
    model_config = ConfigDict(frozen=True)


class PlanetInHouse(_C):
    op: Literal["planet_in_house"] = "planet_in_house"
    planet: Planet
    houses: list[int]
    relative_to: str = "lagna"  # 'lagna' or a planet name


class PlanetInRashi(_C):
    op: Literal["planet_in_rashi"] = "planet_in_rashi"
    planet: Planet
    rashis: list[int]  # 0=Mesha..11=Meena


class PlanetDignity(_C):
    op: Literal["planet_dignity"] = "planet_dignity"
    planet: Planet
    dignities: list[str]


class Conjunction(_C):
    op: Literal["conjunction"] = "conjunction"
    planets: list[Planet] = Field(min_length=2)  # same sidereal rashi (orb-based = planned)


class Retrograde(_C):
    op: Literal["retrograde"] = "retrograde"
    planet: Planet
    value: bool = True


class Combust(_C):
    op: Literal["combust"] = "combust"
    planet: Planet
    value: bool = True


class LordOfHouseInHouses(_C):
    op: Literal["lord_of_house_in_houses"] = "lord_of_house_in_houses"
    house: int
    in_houses: list[int]
    relative_to: str = "lagna"


class NoPlanetsInHouses(_C):
    op: Literal["no_planets_in_houses"] = "no_planets_in_houses"
    relative_to: str
    houses: list[int]
    exclude: list[Planet] = Field(default_factory=list)


class BeneficInfluence(_C):
    """`planet` is in the same sign as, or receives a graha drishti from, a benefic (other than itself).

    Which grahas count as benefic follows the convention documented in `evaluator._benefic_set`
    (adapted from BPHS ch. 3 as printed in the project's OCR; not verified against an edition).
    """
    op: Literal["benefic_influence"] = "benefic_influence"
    planet: Planet


class DashaLord(_C):
    op: Literal["dasha_lord"] = "dasha_lord"
    level: Literal["mahadasha", "antardasha", "pratyantardasha"]
    planets: list[Planet]


class All(_C):
    op: Literal["all"] = "all"
    conditions: list[Condition]


class Any(_C):
    op: Literal["any"] = "any"
    conditions: list[Condition]


class Not(_C):
    op: Literal["not"] = "not"
    condition: Condition


Condition = Annotated[
    PlanetInHouse | PlanetInRashi | PlanetDignity | Conjunction | Retrograde | Combust
    | LordOfHouseInHouses | NoPlanetsInHouses | BeneficInfluence | DashaLord | All | Any | Not,
    Field(discriminator="op"),
]
for _m in (All, Any, Not):
    _m.model_rebuild()


class Valence(str, Enum):
    FAVOURABLE = "traditionally_favourable"
    UNFAVOURABLE = "traditionally_unfavourable"
    MIXED = "mixed"
    NEUTRAL = "neutral"


class EvidenceStatus(str, Enum):
    """Set ONLY by the validation laboratory (Phase 5), never by hand."""
    UNTESTED = "untested"
    SUPPORTED = "supported_out_of_sample"
    NOT_SUPPORTED = "not_supported"


class Exception_(BaseModel):
    model_config = ConfigDict(frozen=True)
    description: str
    condition: Condition
    effect: str  # how the tradition says the rule is modified
    school_note: str = "authors differ; not verified against a specific text"


class Rule(BaseModel):
    model_config = ConfigDict(frozen=True)
    id: str
    version: int = 1
    name: str
    domain: str
    school: str  # e.g. 'parashari', 'jaimini', 'general'
    preconditions: Condition
    interpretation: str  # traditional wording, conditional, not a guaranteed outcome
    valence: Valence
    exceptions: list[Exception_] = Field(default_factory=list)
    contradicts: list[str] = Field(default_factory=list)  # ids of rules in declared conflict
    citations: list[Citation]
    evidence_status: EvidenceStatus = EvidenceStatus.UNTESTED
    confidence: str = "not_assessed"  # qualitative; never a made-up probability
    label: StatementLabel = StatementLabel.TRADITIONAL_INTERPRETATION
    notes: str = ""
