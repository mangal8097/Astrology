"""Prospective forecasting: conditional, auditable, pre-registerable.

Safety constraints enforced in code (spec 2.F):
  * No forecast of death, serious illness, accidents, divorce, pregnancy, or financial ruin -
    such categories are refused, and claim text containing those terms is rejected.
  * No numerical probability is ever emitted. Confidence is a qualitative label derived only
    from how many fixed indicators are active relative to the person's own ordinary-day baseline.
  * Wording is conditional ("within this interpretive framework ...").
  * Every forecast states assumptions, limitations, supporting AND opposing indications, and
    observable criteria fixed in advance.
"""
from __future__ import annotations

from datetime import date, timedelta

from pydantic import BaseModel, ConfigDict

from ..analysis import indicators as I
from ..analysis.events import FORBIDDEN_CLAIM_TERMS, ForecastClaim, RecordKind, RecordLog
from ..analysis.retrospective import control_dates, date_to_jd
from ..chart.builder import Chart

PERIODS = {"30d": 30, "90d": 90, "6m": 182, "12m": 365, "3y": 3 * 365, "5y": 5 * 365}

FORBIDDEN_CATEGORIES = ("death", "serious_illness", "illness", "accident", "divorce", "pregnancy",
                        "financial_ruin", "bankruptcy")
_FORBIDDEN_TERMS = FORBIDDEN_CLAIM_TERMS  # single source of truth, enforced at the log gate too

CONFIDENCE_LEVELS = ("low", "moderate", "elevated")  # never a probability


class RefusedForecast(ValueError):
    """Raised when a requested forecast is outside what this system will produce."""


class Window(BaseModel):
    model_config = ConfigDict(frozen=True)
    start: date
    end: date
    n_samples: int
    mean_score: float
    max_score: int
    peak_score: int
    baseline_mean_score: float
    baseline_top_quintile_score: int
    supporting: list[str]
    opposing: list[str]


class ForecastReport(BaseModel):
    model_config = ConfigDict(frozen=True)
    kind: RecordKind = RecordKind.FORECAST
    category: str
    period_label: str
    made_on: date
    window: Window
    confidence: str
    narrative: str
    alternative_outcomes: list[str]
    assumptions: list[str]
    limitations: list[str]
    observable_criteria: str
    follow_up_date: date
    indicator_set_version: str


def _check_text(text: str) -> None:
    m = _FORBIDDEN_TERMS.search(text)
    if m:
        raise RefusedForecast(
            f"text mentions '{m.group(0)}': forecasts about death, serious illness, accidents, "
            "divorce, pregnancy or financial ruin are not produced by this system")


def make_forecast(chart: Chart, category: str, period: str, made_on: date,
                  sample_every_days: int = 7, ayanamsha: str = "lahiri") -> ForecastReport:
    if category.lower() in FORBIDDEN_CATEGORIES:
        raise RefusedForecast(f"category '{category}' is not forecast by this system")
    if category not in I.CATEGORY_SIGNIFICATION or category == "other":
        raise RefusedForecast(f"category '{category}' has no fixed indicator definition")
    if period not in PERIODS:
        raise ValueError(f"unknown period '{period}'; choose from {sorted(PERIODS)}")
    start = made_on + timedelta(days=1)  # strictly after the day it is made
    end = made_on + timedelta(days=PERIODS[period])
    days = control_dates(start, end, sample_every_days)
    rows = [(d, I.indicators_on(chart, category, date_to_jd(d), ayanamsha)) for d in days]
    scores = [I.score(r) for _, r in rows]
    max_score = len(rows[0][1])

    # Baseline: the same indicators over the person's own ordinary adult life (age 18 to made_on).
    birth = date.fromisoformat(chart.provenance.time.local_iso[:10])
    base_start = date(birth.year + 18, birth.month, min(birth.day, 28))
    base_days = control_dates(base_start, made_on, 30)
    base_scores = sorted(I.score(I.indicators_on(chart, category, date_to_jd(d), ayanamsha))
                         for d in base_days) if base_days else []
    base_mean = sum(base_scores) / len(base_scores) if base_scores else float("nan")
    q80 = base_scores[int(0.8 * (len(base_scores) - 1))] if base_scores else max_score

    # Which indicators are active at the window's strongest sample (supporting) and which are not.
    peak_i = max(range(len(scores)), key=lambda i: scores[i])
    peak_date, peak_inds = rows[peak_i]
    supporting = [f"{i.description} (on {peak_date})" for i in peak_inds if i.value]
    opposing = [f"{i.description} - not active at the window's strongest point" for i in peak_inds if not i.value]
    mean = sum(scores) / len(scores)

    if mean >= q80 and mean > base_mean + 0.5:
        conf = "elevated"
    elif mean > base_mean:
        conf = "moderate"
    else:
        conf = "low"

    pretty = category.replace("_", " ")
    direction = ("more" if mean > base_mean else "fewer (or equally many)")
    narrative = (f"Within this interpretive framework, the period {start} to {end} shows "
                 f"{direction} of the fixed indicators traditionally linked with {pretty} "
                 f"than this chart's own ordinary-day average "
                 f"({mean:.2f} in this window vs {base_mean:.2f} on ordinary days, out of {max_score}). "
                 "This is a traditional association, not a prediction that any such development "
                 "will occur.")
    _check_text(narrative)
    criteria = (f"An outside observer can check, using dated records (documents, messages, "
                f"calendar entries), whether any {pretty} event occurred between {start} and {end}. "
                "Nothing more specific than occurrence within the window is being claimed.")
    follow_up = end + timedelta(days=14)
    return ForecastReport(
        category=category, period_label=period, made_on=made_on,
        window=Window(start=start, end=end, n_samples=len(rows), mean_score=mean, max_score=max_score,
                      peak_score=max(scores), baseline_mean_score=base_mean,
                      baseline_top_quintile_score=q80, supporting=supporting, opposing=opposing),
        confidence=conf, narrative=narrative,
        alternative_outcomes=[
            f"No {pretty} development occurs in the window (the most common outcome in any window).",
            f"A development in the category '{pretty}' occurs for reasons unrelated to these indicators.",
            "A development occurs but is only partly captured by the stated criteria.",
        ],
        assumptions=[
            "Birth data are accurate (birth-time uncertainty not propagated here; run the sweep).",
            (f"Indicator set v{I.INDICATOR_SET_VERSION}, convention {I.SOURCE_STATUS}; Lahiri ayanamsha; "
            "whole-sign houses; Vimshottari year = chart config."),
        ],
        limitations=[
            "No evidence in this project that these indicators predict events; evidence_status is untested.",
            ("Confidence is a qualitative label comparing this window to the person's own baseline, "
            "NOT a calibrated probability."),
            "Dasha and transit indicators are strongly autocorrelated over weeks to years.",
            "Do not use this for medical, legal, or financial decisions.",
        ],
        observable_criteria=criteria, follow_up_date=follow_up,
        indicator_set_version=I.INDICATOR_SET_VERSION)


def register_forecast(log: RecordLog, report: ForecastReport) -> str:
    """Write the forecast into the append-only log BEFORE the window opens; returns the entry hash.

    The log rejects it if the log's own clock says the window has already begun.
    """
    claim = ForecastClaim(
        claim_id=f"{report.category}.{report.period_label}.{report.made_on.isoformat()}",
        category=report.category, window_start=report.window.start, window_end=report.window.end,
        statement=f"At least one {report.category.replace('_', ' ')} event occurs in the window.",
        observable_criteria=report.observable_criteria,
        base_rate_note="Occurrence of some such event in any given window can be common; the "
                       "validation lab compares against this base rate.")
    _check_text(claim.statement)
    entry = log.append(RecordKind.FORECAST, {
        "claims": [claim.model_dump(mode="json")],
        "report": report.model_dump(mode="json"),
    })
    return entry.hash
