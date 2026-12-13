"""Natal chart construction: pure function of (time, place, config). No interpretation here."""
from __future__ import annotations

from datetime import datetime, timedelta

from pydantic import BaseModel, ConfigDict, Field

from ..astronomy import ephemeris as eph
from ..astronomy import panchanga as pg
from ..astronomy.models import BodyPosition, Provenance
from ..astronomy.timeutil import to_time_input
from . import constants as C
from . import dasha, dignity, drishti, vargas


class ChartConfig(BaseModel):
    """Every convention that can change a number is an explicit field (recorded in the output)."""

    model_config = ConfigDict(frozen=True)
    ayanamsha: str = "lahiri"
    node_type: str = "mean"  # 'mean' | 'true' (true node lacks an external reference test)
    house_system: str = "whole_sign"
    dasha_year_days: float = 365.25
    combustion_orbs: dict[str, tuple[float, float]] = Field(
        default_factory=lambda: dict(C.DEFAULT_COMBUSTION_ORBS))
    node_drishti: str = "none"  # 'none' | '7' | '5_7_9'
    vargas: tuple[str, ...] = ("D1", "D9", "D10")
    school: str = "parashari"


class PlanetFacts(BaseModel):
    model_config = ConfigDict(frozen=True)
    position: BodyPosition
    house: int
    dignity: str
    combust: bool
    varga_rashis: dict[str, int]


class Chart(BaseModel):
    model_config = ConfigDict(frozen=True)
    config: ChartConfig
    provenance: Provenance
    lagna_sidereal: float
    lagna_rashi: int
    midheaven_sidereal: float
    planets: dict[str, PlanetFacts]
    varga_lagna: dict[str, int]
    graha_aspects: dict[str, list[str]]
    rashi_aspects: dict[str, list[str]]
    panchanga: dict[str, str | int | float]
    mahadashas: list[dasha.DashaPeriod]
    warnings: list[str]


def build_chart(local: datetime, lat: float, lon: float, *, tz_name: str | None = None,
                utc_offset_hours: float | None = None,
                config: ChartConfig | None = None) -> Chart:
    cfg = config or ChartConfig()
    if cfg.house_system != "whole_sign":
        raise ValueError("only whole_sign houses are implemented")
    ti = to_time_input(local, tz_name=tz_name, utc_offset_hours=utc_offset_hours)
    jd = ti.jd_ut
    bodies = eph.compute_all(jd, cfg.ayanamsha, cfg.node_type)
    ang = pg.angles(jd, lat, lon, cfg.ayanamsha)
    asc = ang.ascendant_sidereal
    sun_lon = bodies["sun"].sidereal_lon
    natal_rashis = {n: b.rashi_index for n, b in bodies.items()}

    planets = {}
    for n, b in bodies.items():
        planets[n] = PlanetFacts(
            position=b,
            house=pg.whole_sign_house(b.sidereal_lon, asc),
            dignity=dignity.dignity(n, b.rashi_index, b.degree_in_rashi, natal_rashis),
            combust=dignity.is_combust(n, b.sidereal_lon, sun_lon, b.retrograde, cfg.combustion_orbs),
            varga_rashis={v: vargas.varga_rashi(v, b.sidereal_lon) for v in cfg.vargas},
        )
    pan = pg.panchanga(jd, cfg.ayanamsha)
    prov = Provenance(
        time=ti, ephemeris=eph.ephemeris_info(),
        frame="apparent geocentric ecliptic of date; sidereal = tropical - true ayanamsha",
        ayanamsha=cfg.ayanamsha, ayanamsha_value_deg=ang.ayanamsha_deg,
        method=f"Skyfield/DE440s; nodes={cfg.node_type}; houses={cfg.house_system}",
        precision_note="positions ~0.1 arcsec vs Horizons; ascendant limited by birth-time accuracy "
                       "(1 min of time ~ 0.25 deg of ascendant motion at minimum)",
        limitations=["Only whole-sign houses implemented", "Only Lahiri ayanamsha implemented"],
    )
    warns = list(ti.warnings) + ([ang.note] if ang.note else [])
    return Chart(
        config=cfg, provenance=prov, lagna_sidereal=asc, lagna_rashi=int(asc // 30),
        midheaven_sidereal=ang.midheaven_sidereal, planets=planets,
        varga_lagna={v: vargas.varga_rashi(v, asc) for v in cfg.vargas},
        graha_aspects=drishti.graha_aspects(natal_rashis, cfg.node_drishti),
        rashi_aspects=drishti.rashi_aspects(natal_rashis),
        panchanga={"tithi": pan.tithi_name, "nakshatra": pan.nakshatra_name, "pada": pan.pada,
                   "yoga": pan.yoga_name, "karana": pan.karana_name},
        mahadashas=dasha.mahadashas(bodies["moon"].sidereal_lon, jd, cfg.dasha_year_days),
        warnings=warns,
    )


# ------------------------------------------------------------ birth-time uncertainty
class SweepResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    n_samples: int
    window_minutes: float
    stable: dict[str, bool]
    values: dict[str, list]
    note: str


def birth_time_sweep(local: datetime, lat: float, lon: float, *, plus_minus_minutes: float,
                     step_minutes: float = 5.0, tz_name: str | None = None,
                     utc_offset_hours: float | None = None, config: ChartConfig | None = None,
                     eval_jd_offset_days: float | None = None) -> SweepResult:
    """Build charts across [t - w, t + w] and report which conclusions do not change.

    Checked facts: lagna rashi, D9 lagna, Moon rashi and nakshatra/pada, and (optionally) the
    Vimshottari mahadasha+antardasha lord `eval_jd_offset_days` after birth. This does NOT
    rectify the birth time; it only shows how fragile each fact is.
    """
    cfg = config or ChartConfig(vargas=("D1", "D9"))
    if "D9" not in cfg.vargas:
        cfg = cfg.model_copy(update={"vargas": (*cfg.vargas, "D9")})
    n = int(2 * plus_minus_minutes / step_minutes) + 1
    facts: dict[str, list] = {k: [] for k in ("lagna_rashi", "d9_lagna", "moon_rashi", "moon_nakshatra_pada")}
    if eval_jd_offset_days is not None:
        facts["md_ad_at_offset"] = []
    for i in range(n):
        t = local + timedelta(minutes=-plus_minus_minutes + i * step_minutes)
        ch = build_chart(t, lat, lon, tz_name=tz_name, utc_offset_hours=utc_offset_hours, config=cfg)
        moon = ch.planets["moon"].position
        facts["lagna_rashi"].append(ch.lagna_rashi)
        facts["d9_lagna"].append(ch.varga_lagna["D9"])
        facts["moon_rashi"].append(moon.rashi_index)
        facts["moon_nakshatra_pada"].append((moon.nakshatra_index, moon.nakshatra_pada))
        if eval_jd_offset_days is not None:
            md, ad, _ = dasha.active_periods(
                ch.mahadashas, ch.provenance.time.jd_ut + eval_jd_offset_days)
            facts["md_ad_at_offset"].append((md.lord, ad.lord))
    stable = {k: len(set(map(str, v))) == 1 for k, v in facts.items()}
    return SweepResult(
        n_samples=n, window_minutes=plus_minus_minutes, stable=stable, values=facts,
        note="Stability within the sampled window only; step size may miss brief changes.")
