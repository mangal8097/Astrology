"""Contradiction Auditor and Validation challenger (spec section 5, roles 7 and 8).

Deterministic checks - no LLM. The auditor can *challenge* a forecast report or a rule-engine report;
it cannot alter them. It returns Findings with severity; `blocking` findings should stop publication.
"""
from __future__ import annotations

import re
from datetime import date

from pydantic import BaseModel, ConfigDict

from ..analysis import indicators as I
from ..analysis.events import FORBIDDEN_CLAIM_TERMS
from ..forecast.engine import ForecastReport
from ..knowledge.models import Verification
from ..knowledge.registry import Registry
from ..rules.engine import EngineReport
from ..rules.schema import EvidenceStatus

_PROB = re.compile(r"\b\d{1,3}(\.\d+)?\s*(%|percent|per cent)\b|\bprobability\b|\bodds\b|\bchance of\b", re.IGNORECASE)
_CERTAIN = re.compile(r"\b(will certainly|definitely will|is guaranteed|guaranteed|inevitabl\w+|"
                      r"destined to|for sure|without doubt)\b", re.IGNORECASE)


class Finding(BaseModel):
    model_config = ConfigDict(frozen=True)
    severity: str  # blocking | warning | info
    code: str
    message: str


def audit_forecast(report: ForecastReport, today: date) -> list[Finding]:
    f: list[Finding] = []
    text = " ".join([report.narrative, report.observable_criteria, *report.alternative_outcomes])
    if report.window.start <= today:
        f.append(Finding(severity="blocking", code="RETROSPECTIVE_AS_FORECAST",
                         message=f"window starts {report.window.start}, not after {today}"))
    if _PROB.search(text):
        f.append(Finding(severity="blocking", code="INVENTED_PROBABILITY",
                         message="numerical probability/odds language without a validated model"))
    if _CERTAIN.search(text):
        f.append(Finding(severity="blocking", code="CERTAINTY_LANGUAGE",
                         message="deterministic phrasing about an uncertain event"))
    if m := FORBIDDEN_CLAIM_TERMS.search(text):
        f.append(Finding(severity="blocking", code="FORBIDDEN_TOPIC", message=f"mentions '{m.group(0)}'"))
    if "within this interpretive framework" not in report.narrative.lower():
        f.append(Finding(severity="warning", code="MISSING_CONDITIONAL_FRAMING",
                         message="narrative lacks the required conditional framing"))
    if not report.observable_criteria.strip():
        f.append(Finding(severity="blocking", code="NO_CRITERIA", message="no observable evaluation criteria"))
    if not report.alternative_outcomes or not report.limitations or not report.assumptions:
        f.append(Finding(severity="blocking", code="MISSING_SECTIONS",
                         message="alternatives, assumptions and limitations are all required"))
    if report.indicator_set_version != I.INDICATOR_SET_VERSION:
        f.append(Finding(severity="warning", code="STALE_INDICATOR_VERSION",
                         message=f"report v{report.indicator_set_version} vs current v{I.INDICATOR_SET_VERSION}"))
    if report.confidence == "elevated" and report.window.mean_score <= report.window.baseline_mean_score:
        f.append(Finding(severity="blocking", code="CONFIDENCE_NOT_SUPPORTED",
                         message="'elevated' confidence but window is not above own baseline"))
    if report.window.n_samples < 8:
        f.append(Finding(severity="warning", code="THIN_SAMPLING",
                         message=f"only {report.window.n_samples} samples across the window"))
    # Challenge from the Validation side: untested indicators cannot support 'elevated' wording.
    f.append(Finding(severity="info", code="UNTESTED_INDICATORS",
                     message="indicator set has no out-of-sample validation; treat as a description of "
                             "traditional associations only"))
    return f


def audit_rule_report(report: EngineReport, registry: Registry) -> list[Finding]:
    f: list[Finding] = []
    for c in report.conflicts:
        f.append(Finding(severity="warning", code="CONFLICTING_RULES",
                         message=f"{c.rule_ids[0]} vs {c.rule_ids[1]} ({c.kind}): {c.note}"))
    for r in report.fired:
        rule = registry.rules[r.rule_id]
        if not any(c.verification is Verification.VERIFIED for c in rule.citations):
            f.append(Finding(severity="warning", code="UNVERIFIED_CITATION",
                             message=f"{rule.id} has no verified citation; do not present as scripture"))
        if rule.evidence_status is EvidenceStatus.UNTESTED:
            f.append(Finding(severity="info", code="UNTESTED_RULE", message=f"{rule.id} is untested"))
        if r.triggered_exceptions:
            f.append(Finding(severity="info", code="EXCEPTION_TRIGGERED",
                             message=f"{rule.id}: {'; '.join(r.triggered_exceptions)}"))
        if r.undecidable_exceptions:
            f.append(Finding(severity="warning", code="UNDECIDABLE_EXCEPTION",
                             message=f"{rule.id}: exception(s) could not be evaluated"))
    if report.undecidable:
        f.append(Finding(severity="info", code="UNDECIDABLE_RULES",
                         message=f"{len(report.undecidable)} rule(s) lacked data (e.g. no dasha date)"))
    return f


def has_blocking(findings: list[Finding]) -> bool:
    return any(x.severity == "blocking" for x in findings)
