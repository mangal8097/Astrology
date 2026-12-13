"""Retrospective event analysis with an explicit control distribution.

For each event: evaluate the fixed indicator set at the event date, then compare the score with
the scores on control dates sampled at a regular interval across the control window. Reported:
the indicator list (supporting AND absent), the score, and the percentile among control dates.

What this is NOT: it does not search for rules that fit, it does not tune anything to the
event, and its output carries `RecordKind.RETROSPECTIVE` - an after-the-fact interpretation,
never to be presented as a forecast. A high percentile for one event is weak evidence; with
many events and many categories some will look good by chance (multiplicity is handled in the
Phase 5 validation lab, and `analyse_events` reports the expected-by-chance count).
"""
from __future__ import annotations

from datetime import date, timedelta

from pydantic import BaseModel, ConfigDict

from ..astronomy.timeutil import timescale
from ..chart.builder import Chart
from . import indicators as I
from .events import LifeEvent, RecordKind


def date_to_jd(d: date, hour: float = 12.0) -> float:
    return float(timescale().utc(d.year, d.month, d.day, hour).ut1)


class IndicatorReading(BaseModel):
    model_config = ConfigDict(frozen=True)
    key: str
    description: str
    value: bool
    base_rate: float  # fraction of control dates on which this indicator is true


class EventAnalysis(BaseModel):
    model_config = ConfigDict(frozen=True)
    kind: RecordKind = RecordKind.RETROSPECTIVE
    event_id: str
    category: str
    event_date_used: str  # midpoint if a range was given
    indicator_set_version: str
    readings: list[IndicatorReading]
    score: int
    max_score: int
    control_n: int
    control_scores_mean: float
    percentile_vs_control: float  # share of control dates with score STRICTLY lower
    share_control_at_or_above: float  # control dates scoring >= event score (a p-like quantity)
    caveats: list[str]


def control_dates(start: date, end: date, interval_days: int) -> list[date]:
    out, d = [], start
    while d <= end:
        out.append(d)
        d += timedelta(days=interval_days)
    return out


def analyse_event(chart: Chart, event: LifeEvent, control_start: date, control_end: date,
                  control_interval_days: int = 30, ayanamsha: str = "lahiri") -> EventAnalysis:
    mid = event.start if event.end is None else event.start + (event.end - event.start) / 2
    ev_jd = date_to_jd(mid)
    inds = I.indicators_on(chart, event.category, ev_jd, ayanamsha)
    ctrl_dates = [d for d in control_dates(control_start, control_end, control_interval_days)
                  if abs((d - mid).days) > 60]  # exclude the neighbourhood of the event itself
    ctrl = [I.indicators_on(chart, event.category, date_to_jd(d), ayanamsha) for d in ctrl_dates]
    ctrl_scores = [I.score(c) for c in ctrl]
    sc = I.score(inds)
    n = len(ctrl_scores) or 1
    readings = []
    for i, ind in enumerate(inds):
        br = sum(c[i].value for c in ctrl) / n if ctrl else float("nan")
        readings.append(IndicatorReading(key=ind.key, description=ind.description,
                                         value=ind.value, base_rate=br))
    caveats = [
        (f"Indicator set v{I.INDICATOR_SET_VERSION} is a fixed convention ({I.SOURCE_STATUS}), "
        "fixed before this event was examined."),
        "Interpretation produced after the event date: retrospective, not a forecast.",
        "House/significator mappings are not verified against a specific classical text.",
    ]
    if event.date_certainty != "exact":
        caveats.append(f"Event date is {event.date_certainty}; midpoint used.")
    if len(ctrl_scores) < 30:
        caveats.append("Small control sample; percentile is unstable.")
    for r in readings:
        if r.base_rate >= 0.9 or r.base_rate <= 0.02:
            caveats.append(f"Indicator '{r.key}' is true on {r.base_rate:.0%} of control dates: it "
                           "cannot discriminate this event from ordinary dates.")
    n_md = len({(m.lord, m.start_jd) for d in ctrl_dates
                for m in [I.D.active_periods(chart.mahadashas, date_to_jd(d))[0]]})
    caveats.append(f"Control dates are strongly autocorrelated (they span only {n_md} mahadasha "
                   "period(s)); the effective control sample is far smaller than its nominal size.")
    return EventAnalysis(
        event_id=event.id, category=event.category, event_date_used=mid.isoformat(),
        indicator_set_version=I.INDICATOR_SET_VERSION, readings=readings, score=sc,
        max_score=len(inds), control_n=len(ctrl_scores),
        control_scores_mean=sum(ctrl_scores) / n,
        percentile_vs_control=sum(s < sc for s in ctrl_scores) / n,
        share_control_at_or_above=sum(s >= sc for s in ctrl_scores) / n, caveats=caveats)


class PortfolioSummary(BaseModel):
    model_config = ConfigDict(frozen=True)
    n_events: int
    n_events_scoring_in_top_quintile: int
    expected_by_chance: float
    note: str


def summarise(analyses: list[EventAnalysis]) -> PortfolioSummary:
    """How many events scored in the top 20% of control dates vs. what chance alone would give.

    Uses share_control_at_or_above <= 0.2 as 'top quintile'. Descriptive only - not a test.
    """
    n = len(analyses)
    k = sum(a.share_control_at_or_above <= 0.2 for a in analyses)
    return PortfolioSummary(
        n_events=n, n_events_scoring_in_top_quintile=k, expected_by_chance=0.2 * n,
        note=("Descriptive only. With few events the gap from chance is not statistically "
              "meaningful; formal testing with permutation baselines is done in the validation lab."))
