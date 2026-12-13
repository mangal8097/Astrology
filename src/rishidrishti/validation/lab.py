"""Validation laboratory: does the fixed indicator set beat chance and base rates?

Procedure per (person, category) hypothesis H: "events of this category occur on dates with higher
indicator scores than ordinary dates".
  1. Score each real event date with the frozen indicator set (analysis.indicators).
  2. Score `n_controls` ordinary dates sampled uniformly (seeded) across the control window,
     excluding a buffer around every event.
  3. One-sided permutation test on the mean score difference (events vs controls).
  4. Across all hypotheses tested: Holm (FWER) and Benjamini-Hochberg (FDR) correction.
Results are reported with the count of hypotheses tried, so selective reporting is visible.

Leakage rules enforced by `split_by_person`: splits are by PERSON, never by event; no person's
dates cross splits; indicator definitions are frozen (version string recorded) before the test split
is touched. The lab refuses to evaluate the test split twice (`TestSplitGuard`).
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, timedelta

from pydantic import BaseModel, ConfigDict

from ..analysis import indicators as I
from ..analysis.events import LifeEvent
from ..analysis.retrospective import date_to_jd
from ..chart.builder import Chart
from . import stats


@dataclass(frozen=True)
class Person:
    pid: str
    chart: Chart
    events: tuple[LifeEvent, ...]
    window_start: date
    window_end: date


class HypothesisResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    person_id: str
    category: str
    n_events: int
    n_controls: int
    mean_event_score: float
    mean_control_score: float
    observed_diff: float
    p_value: float
    significant_holm: bool = False
    significant_bh: bool = False


class LabReport(BaseModel):
    model_config = ConfigDict(frozen=True)
    indicator_set_version: str
    n_hypotheses_tested: int
    n_below_p05_uncorrected: int
    expected_below_p05_by_chance: float
    n_significant_holm: int
    n_significant_bh: int
    results: list[HypothesisResult]
    verdict: str
    caveats: list[str]


def _score_at(chart: Chart, category: str, d: date) -> int:
    return I.score(I.indicators_on(chart, category, date_to_jd(d)))


def sample_control_dates(start: date, end: date, event_dates: list[date], n: int, buffer_days: int,
                         seed: int) -> list[date]:
    span = (end - start).days
    if span <= 0:
        raise ValueError("control window must have positive length")
    rng = random.Random(seed)
    out: list[date] = []
    tries = 0
    while len(out) < n and tries < n * 200:
        tries += 1
        d = start + timedelta(days=rng.randrange(span + 1))
        if all(abs((d - e).days) > buffer_days for e in event_dates):
            out.append(d)
    if len(out) < n:
        raise ValueError("could not sample enough control dates outside the event buffers")
    return out


def test_hypothesis(person: Person, category: str, n_controls: int = 120, buffer_days: int = 30,
                    n_perm: int = 4000, seed: int = 0) -> HypothesisResult:
    evs = [e for e in person.events if e.category == category]
    if len(evs) < 3:
        raise ValueError(f"need >= 3 events of one category for a meaningful test, got {len(evs)}")
    ev_dates = [e.start for e in evs]
    outside = [d for d in ev_dates if not person.window_start <= d <= person.window_end]
    if outside:
        # Controls are drawn only from the window, so events outside it would be compared against
        # dates from a different period (and a different dasha/transit regime): a silent bias.
        raise ValueError(f"{len(outside)} event(s) of '{category}' for person '{person.pid}' fall outside "
                         f"the control window {person.window_start}..{person.window_end}")
    ctrl = sample_control_dates(person.window_start, person.window_end, ev_dates, n_controls,
                                buffer_days, seed)
    es = [_score_at(person.chart, category, d) for d in ev_dates]
    cs = [_score_at(person.chart, category, d) for d in ctrl]
    obs, p = stats.permutation_pvalue(stats.mean_diff, es, cs, n_perm=n_perm, seed=seed + 1)
    return HypothesisResult(
        person_id=person.pid, category=category, n_events=len(es), n_controls=len(cs),
        mean_event_score=sum(es) / len(es), mean_control_score=sum(cs) / len(cs),
        observed_diff=obs, p_value=p)


def estimate_scored_dates(persons: list[Person], categories: list[str] | None, n_controls: int) -> int:
    """Number of dates `run_lab` would score (the dominant cost, ~8 ms each). Mirrors run_lab's
    selection rule exactly so a caller can refuse oversized requests before doing any work."""
    total = 0
    for person in persons:
        for cat in categories or sorted({e.category for e in person.events}):
            n = sum(e.category == cat for e in person.events)
            if cat != "other" and n >= 3:
                total += n + n_controls
    return total


def run_lab(persons: list[Person], categories: list[str] | None = None, *, n_controls: int = 120,
            n_perm: int = 4000, seed: int = 0, alpha: float = 0.05) -> LabReport:
    """Test every (person, category) with >= 3 events, then correct across ALL of them."""
    results: list[HypothesisResult] = []
    for pi, person in enumerate(persons):
        cats = categories or sorted({e.category for e in person.events})
        for ci, cat in enumerate(cats):
            if cat == "other" or sum(e.category == cat for e in person.events) < 3:
                continue
            results.append(test_hypothesis(person, cat, n_controls, n_perm=n_perm,
                                           seed=seed + 1000 * pi + 17 * ci))
    pv = [r.p_value for r in results]
    holm = stats.holm_bonferroni(pv, alpha) if pv else []
    bh = stats.benjamini_hochberg(pv, alpha) if pv else []
    final = [r.model_copy(update={"significant_holm": h, "significant_bh": b})
             for r, h, b in zip(results, holm, bh, strict=True)]
    below = sum(p < alpha for p in pv)
    n_holm, n_bh = sum(holm), sum(bh)
    if not final:
        verdict = "No testable hypotheses (need >= 3 events per person-category)."
    elif n_holm > 0:
        verdict = (f"{n_holm} hypothesis(es) survive Holm correction. This is an association in these "
                   "data under this indicator set, not causation, and needs replication on held-out people.")
    elif n_bh > 0:
        verdict = (f"{n_bh} hypothesis(es) pass FDR control but none pass family-wise (Holm) control: "
                   "suggestive at most.")
    else:
        verdict = ("No hypothesis survives multiple-comparison correction. The indicators do not "
                   "outperform shuffled-date baselines in these data.")
    return LabReport(
        indicator_set_version=I.INDICATOR_SET_VERSION, n_hypotheses_tested=len(final),
        n_below_p05_uncorrected=below, expected_below_p05_by_chance=alpha * len(final),
        n_significant_holm=n_holm, n_significant_bh=n_bh, results=final, verdict=verdict,
        caveats=[
            ("Dashas last years, so ordinary dates are strongly autocorrelated; the permutation null "
            "treats scored dates as exchangeable, which is optimistic. Treat p-values as approximate."),
            ("Indicators are a fixed convention (UNVERIFIED_CONVENTION); a null result says nothing "
            "about other possible rule definitions, and a positive result says nothing about causation."),
            "Self-reported event dates and subjective category assignment are not audited.",
        ])


# ------------------------------------------------------------------ splitting / leakage
def split_by_person(pids: list[str], train: float = 0.5, validation: float = 0.25, seed: int = 0
                    ) -> dict[str, list[str]]:
    """Deterministic person-level split. No person appears in two splits."""
    if len(set(pids)) != len(pids):
        raise ValueError("duplicate person ids")
    if not 0 < train < 1 or not 0 <= validation < 1 or train + validation >= 1:
        raise ValueError("invalid split fractions")
    rng = random.Random(seed)
    order = sorted(pids)
    rng.shuffle(order)
    n_tr = max(1, round(train * len(order)))
    n_va = round(validation * len(order))
    return {"train": order[:n_tr], "validation": order[n_tr:n_tr + n_va], "test": order[n_tr + n_va:]}


class TestSplitGuard:
    """One-shot access to the test split: a second evaluation raises."""

    __test__ = False  # not a pytest class

    def __init__(self, test_pids: list[str]) -> None:
        self._pids = list(test_pids)
        self._used = False
        self.frozen_indicator_version: str | None = None

    def freeze(self) -> None:
        self.frozen_indicator_version = I.INDICATOR_SET_VERSION

    def evaluate(self, fn):
        if self.frozen_indicator_version is None:
            raise RuntimeError("freeze() the indicator set before touching the test split")
        if self.frozen_indicator_version != I.INDICATOR_SET_VERSION:
            raise RuntimeError("indicator set changed after freezing; test split is now contaminated")
        if self._used:
            raise RuntimeError("test split already evaluated once; refusing a second look")
        self._used = True
        return fn(self._pids)
