"""Shared, typed data contracts for the astronomy layer.

Every result carries a `Provenance` so that any number shown to a user can be traced to
its inputs, ephemeris, coordinate frame, ayanamsha and method (spec section 2.A).
Statement labels follow spec section 8.
"""
from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class StatementLabel(str, Enum):
    ASTRONOMICAL_FACT = "astronomical_fact"
    TRADITIONAL_TEXTUAL_RULE = "traditional_textual_rule"
    TRADITIONAL_INTERPRETATION = "traditional_astrological_interpretation"
    EMPIRICAL_FINDING = "empirical_finding"
    AI_HYPOTHESIS = "ai_generated_hypothesis"
    UNVERIFIABLE = "unknown_or_unverifiable"


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class TimeInput(Frozen):
    """How a civil time was converted to UTC. Surfaces the historical-timezone risks."""

    local_iso: str
    tz_name: str | None
    utc_offset_hours: float
    utc_iso: str
    jd_ut: float
    jd_tt: float
    delta_t_seconds: float
    warnings: list[str] = Field(default_factory=list)


class EphemerisInfo(Frozen):
    name: str
    version_note: str
    kernel_file: str
    kernel_sha256: str | None
    coverage: str
    licence: str


class Provenance(Frozen):
    time: TimeInput
    ephemeris: EphemerisInfo
    frame: str
    ayanamsha: str | None
    ayanamsha_value_deg: float | None
    method: str
    precision_note: str
    limitations: list[str] = Field(default_factory=list)


class BodyPosition(Frozen):
    name: str
    tropical_lon: float  # apparent, true equinox/ecliptic of date, degrees
    sidereal_lon: float | None  # tropical_lon - true ayanamsha, degrees [0,360)
    lat: float  # ecliptic latitude of date, degrees
    declination: float | None  # true equator of date, degrees
    lon_speed_deg_per_day: float
    retrograde: bool
    distance_au: float | None
    rashi_index: int | None  # 0=Mesha..11=Meena (sidereal)
    degree_in_rashi: float | None
    nakshatra_index: int | None  # 0=Ashwini..26=Revati
    nakshatra_pada: int | None  # 1..4
    label: StatementLabel = StatementLabel.ASTRONOMICAL_FACT
