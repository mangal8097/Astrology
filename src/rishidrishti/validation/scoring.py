"""Scoring of resolved prospective forecasts against base-rate baselines.

A forecast claim says "at least one <category> event occurs in [start,end]". Once the follow-up date
passes, the outcome is recorded (hit/miss) via a separate append-only log entry carrying a reference
to the forecast entry hash - outcomes can never edit the forecast itself.

The only probabilistic baseline available without a trained model is the base rate: the long-run
share of windows of that length containing such an event. The agent emits NO probabilities, so
the honest comparison is hit-rate vs base-rate, with an exact binomial test and CI.
"""
from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict

from ..analysis.events import RecordKind, RecordLog
from . import stats

OUTCOME_KIND = RecordKind.RETROSPECTIVE  # outcomes are recorded after the fact by definition


class ScoredSet(BaseModel):
    model_config = ConfigDict(frozen=True)
    n_resolved: int
    n_hits: int
    hit_rate: float | None
    base_rate: float
    ci95: tuple[float, float] | None
    p_value_vs_base_rate: float | None
    minimum_detectable_hit_rate: float | None
    verdict: str


def record_outcome(log: RecordLog, forecast_hash: str, claim_id: str, occurred: bool,
                   evidence: str, resolved_on: date) -> str:
    """Append an outcome referencing a forecast entry. Refuses unknown/duplicate/premature outcomes."""
    entry = next((e for e in log.entries if e.hash == forecast_hash), None)
    if entry is None or entry.kind is not RecordKind.FORECAST:
        raise ValueError("forecast_hash does not refer to a logged forecast")
    claims = {c["claim_id"]: c for c in entry.payload["claims"]}
    if claim_id not in claims:
        raise ValueError(f"unknown claim '{claim_id}'")
    for e in log.entries:
        if e.payload.get("outcome_for") == forecast_hash and e.payload.get("claim_id") == claim_id:
            raise ValueError("outcome already recorded for this claim; outcomes are not editable")
    if resolved_on <= date.fromisoformat(claims[claim_id]["window_end"]):
        raise ValueError("cannot resolve a claim before its window has ended")
    if not evidence.strip():
        raise ValueError("an outcome must cite evidence (a dated record)")
    return log.append(OUTCOME_KIND, {"outcome_for": forecast_hash, "claim_id": claim_id,
                                    "occurred": bool(occurred), "evidence": evidence,
                                    "resolved_on": resolved_on.isoformat()}).hash


def score_log(log: RecordLog, base_rate: float, alpha: float = 0.05) -> ScoredSet:
    if not 0.0 < base_rate < 1.0:
        raise ValueError("base_rate must be strictly between 0 and 1")
    log.verify()
    outcomes = [e.payload for e in log.entries if "outcome_for" in e.payload]
    n, k = len(outcomes), sum(o["occurred"] for o in outcomes)
    if n == 0:
        return ScoredSet(n_resolved=0, n_hits=0, hit_rate=None, base_rate=base_rate, ci95=None,
                         p_value_vs_base_rate=None, minimum_detectable_hit_rate=None,
                         verdict="No resolved forecasts yet.")
    p = stats.binomial_sf(k, n, base_rate)
    lo, hi = stats.clopper_pearson(k, n, alpha)
    mde = stats.minimum_detectable_effect_binomial(n, base_rate, alpha)
    if p <= alpha:
        v = (f"Hit rate {k}/{n} exceeds the stated base rate {base_rate:.2f} (one-sided exact p={p:.4f}). "
             "Needs a pre-registered replication; a stated base rate that is too low would manufacture this.")
    else:
        v = (f"Hit rate {k}/{n} is not distinguishable from the stated base rate {base_rate:.2f} "
             f"(p={p:.3f}). With n={n} only hit rates >= {mde:.2f} were detectable."
             if mde else f"Hit rate {k}/{n} not distinguishable from base rate {base_rate:.2f}; n too small.")
    return ScoredSet(n_resolved=n, n_hits=k, hit_rate=k / n, base_rate=base_rate, ci95=(lo, hi),
                     p_value_vs_base_rate=p, minimum_detectable_hit_rate=mde, verdict=v)
