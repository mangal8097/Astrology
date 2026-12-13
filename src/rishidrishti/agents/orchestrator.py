"""Nine specialist agents sharing one typed CaseFile.

Honest scope: these agents are deterministic components that call the tested modules; the LLM
(optional) is used only by the Chief Synthesis Agent to phrase text from the facts, with grounding
verification (agents/llm.py). 'Agent' here means a role with a typed input/output contract, not an
autonomous LLM planner. A CaseFile section can be written once by its owning agent; the synthesis
agent reads sections and cannot modify them.

Roles (spec section 5):
 1 AstronomicalComputation   2 ChartConstruction   3 SanskritResearch   4 JyotishaRules
 5 HistoricalAnalysis        6 Forecasting         7 Validation         8 ContradictionAuditor
 9 ChiefSynthesis
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from ..analysis.events import LifeEvent
from ..analysis.retrospective import analyse_event
from ..astronomy.models import StatementLabel
from ..chart.builder import Chart, ChartConfig, build_chart
from ..forecast.engine import RefusedForecast, make_forecast
from ..knowledge.registry import Registry
from ..rules.engine import load_seed_registry, run_rules
from ..validation.auditor import Finding, audit_forecast, audit_rule_report, has_blocking
from .llm import Provider, TemplateProvider, explain


class SectionLocked(RuntimeError):
    pass


@dataclass
class CaseFile:
    """Shared structured record. Each section is write-once and tagged with its author."""

    request: dict
    _sections: dict[str, Any] = field(default_factory=dict)
    _authors: dict[str, str] = field(default_factory=dict)

    def put(self, section: str, author: str, value: Any) -> None:
        if section in self._sections:
            raise SectionLocked(f"section '{section}' already written by {self._authors[section]}")
        self._sections[section] = value
        self._authors[section] = author

    def get(self, section: str) -> Any:
        return self._sections[section]

    def has(self, section: str) -> bool:
        return section in self._sections

    @property
    def authors(self) -> dict[str, str]:
        """Public sections only; underscore-prefixed sections are internal working objects."""
        return {k: v for k, v in self._authors.items() if not k.startswith("_")}


@dataclass(frozen=True)
class BirthRequest:
    local: datetime
    lat: float
    lon: float
    tz_name: str | None = None
    utc_offset_hours: float | None = None
    config: ChartConfig = field(default_factory=ChartConfig)


class AstronomicalComputationAgent:
    name = "astronomical_computation"

    def run(self, case: CaseFile, b: BirthRequest) -> None:
        chart = build_chart(b.local, b.lat, b.lon, tz_name=b.tz_name, utc_offset_hours=b.utc_offset_hours,
                            config=b.config)
        case.put("provenance", self.name, chart.provenance)  # time, ephemeris, ayanamsha, method
        case.put("_chart", self.name, chart)  # built here; ChartConstruction presents it


class ChartConstructionAgent:
    name = "chart_construction"

    def run(self, case: CaseFile) -> None:
        chart: Chart = case.get("_chart")
        case.put("chart_summary", self.name, {
            "lagna_rashi": chart.lagna_rashi, "lagna_sidereal_deg": round(chart.lagna_sidereal, 4),
            "planets": {n: {"rashi": p.position.rashi_index, "deg_in_rashi": round(p.position.degree_in_rashi, 4),
                            "house": p.house, "dignity": p.dignity, "retrograde": p.position.retrograde,
                            "combust": p.combust} for n, p in chart.planets.items()},
            "panchanga": chart.panchanga, "label": StatementLabel.ASTRONOMICAL_FACT.value})


class SanskritResearchAgent:
    name = "sanskrit_research"

    def __init__(self, registry: Registry) -> None:
        self.registry = registry

    def run(self, case: CaseFile, query: str | None = None) -> None:
        hits = self.registry.search(query, k=5) if query else []
        case.put("citations", self.name, {
            "query": query,
            "records": [{"rule_id": r.id, "name": r.name,
                         "verified": any(c.verification.value == "verified" for c in r.citations),
                         "locators": [c.locator for c in r.citations]} for r, _ in hits],
            "verification_summary": self.registry.verification_summary(),
            "note": "Retrieval returns only records that exist in the registry; unverified records are marked."})


class JyotishaRulesAgent:
    name = "jyotisha_rules"

    def __init__(self, registry: Registry) -> None:
        self.registry = registry

    def run(self, case: CaseFile, at_jd: float | None = None) -> None:
        rep = run_rules(self.registry, case.get("_chart"), at_jd)
        case.put("_rule_report", self.name, rep)
        case.put("rules", self.name, {
            "fired": [{"id": r.rule_id, "exceptions": r.triggered_exceptions} for r in rep.fired],
            "undecidable": rep.undecidable, "conflicts": [(c.kind, c.rule_ids) for c in rep.conflicts],
            "disclaimer": rep.disclaimer, "label": StatementLabel.TRADITIONAL_INTERPRETATION.value})


class HistoricalAnalysisAgent:
    name = "historical_analysis"

    def run(self, case: CaseFile, events: list[LifeEvent], control_start: date, control_end: date) -> None:
        out = [analyse_event(case.get("_chart"), e, control_start, control_end, 30) for e in events]
        case.put("historical", self.name, {
            "analyses": [a.model_dump(mode="json") for a in out],
            "label": StatementLabel.AI_HYPOTHESIS.value,
            "note": "Retrospective interpretations written after the events; not forecasts."})


class ForecastingAgent:
    name = "forecasting"

    def run(self, case: CaseFile, category: str, period: str, made_on: date) -> None:
        try:
            f = make_forecast(case.get("_chart"), category, period, made_on, sample_every_days=14)
        except RefusedForecast as e:
            case.put("forecast", self.name, {"refused": str(e)})
            return
        case.put("_forecast", self.name, f)
        case.put("forecast", self.name, {**f.model_dump(mode="json"),
                                         "label": StatementLabel.TRADITIONAL_INTERPRETATION.value})


class ValidationAgent:
    """Challenges the Forecasting Agent: re-derives its claims from the chart and the checker rules."""

    name = "validation"

    def run(self, case: CaseFile, today: date) -> None:
        if not case.has("_forecast"):
            case.put("validation", self.name, {"status": "no forecast to challenge"})
            return
        f = case.get("_forecast")
        again = make_forecast(case.get("_chart"), f.category, f.period_label, f.made_on, sample_every_days=14)
        findings = audit_forecast(f, today)
        reproducible = again == f
        if not reproducible:
            findings.append(Finding(severity="blocking", code="NOT_REPRODUCIBLE",
                                    message="re-running the forecast gave a different result"))
        case.put("validation", self.name, {
            "reproducible": reproducible, "blocking": has_blocking(findings),
            "findings": [x.model_dump() for x in findings],
            "empirical_status": "no out-of-sample evidence for the indicator set",
            "label": StatementLabel.EMPIRICAL_FINDING.value})


class ContradictionAuditorAgent:
    name = "contradiction_auditor"

    def __init__(self, registry: Registry) -> None:
        self.registry = registry

    def run(self, case: CaseFile) -> None:
        findings = audit_rule_report(case.get("_rule_report"), self.registry) if case.has("_rule_report") else []
        case.put("audit", self.name, {"findings": [x.model_dump() for x in findings],
                                      "blocking": has_blocking(findings)})


class ChiefSynthesisAgent:
    """Assembles the report from sections. It cannot change any section; it only reads them."""

    name = "chief_synthesis"

    def __init__(self, provider: Provider | None = None) -> None:
        self.provider = provider or TemplateProvider()

    def run(self, case: CaseFile) -> dict:
        facts = {k: case.get(k) for k in ("chart_summary", "rules", "forecast") if case.has(k)}
        fc = case.get("forecast") if case.has("forecast") else None
        withheld = bool(case.has("validation") and case.get("validation").get("blocking"))
        text, used = explain(self.provider, _flatten_for_llm(facts))
        report = {
            "provenance": case.get("provenance").model_dump(mode="json"),
            "chart": case.get("chart_summary"),
            "citations": case.get("citations") if case.has("citations") else None,
            "rules": case.get("rules") if case.has("rules") else None,
            "historical": case.get("historical") if case.has("historical") else None,
            "forecast": None if withheld else fc,
            "forecast_withheld_reason": "validation agent raised blocking findings" if withheld else None,
            "validation": case.get("validation") if case.has("validation") else None,
            "audit": case.get("audit") if case.has("audit") else None,
            "narrative": text, "narrative_provider": used,
            "section_authors": case.authors,
            "statement_labels": [x.value for x in StatementLabel],
        }
        return report


def _flatten_for_llm(facts: dict) -> dict:
    """Closed bundle of scalar facts for the explanation step (no free text from users)."""
    out: dict = {}
    cs = facts.get("chart_summary")
    if cs:
        out["lagna_rashi"] = cs["lagna_rashi"]
        out["lagna_sidereal_deg"] = cs["lagna_sidereal_deg"]
    r = facts.get("rules")
    if r:
        out["rules_fired"] = len(r["fired"])
    f = facts.get("forecast")
    if f and "refused" not in f:
        out["forecast_confidence"] = f["confidence"]
    return out


def run_pipeline(birth: BirthRequest, *, query: str | None = None, events: list[LifeEvent] | None = None,
                 forecast: tuple[str, str] | None = None, today: date | None = None,
                 registry: Registry | None = None, provider: Provider | None = None) -> dict:
    """Run all agents in order and return the Chief Synthesis report."""
    today = today or date.today()
    reg = registry or load_seed_registry()
    case = CaseFile(request={"query": query, "forecast": forecast})
    AstronomicalComputationAgent().run(case, birth)
    ChartConstructionAgent().run(case)
    SanskritResearchAgent(reg).run(case, query)
    JyotishaRulesAgent(reg).run(case)
    if events:
        chart: Chart = case.get("_chart")
        b = date.fromisoformat(chart.provenance.time.local_iso[:10])
        HistoricalAnalysisAgent().run(case, events, date(b.year + 18, b.month, min(b.day, 28)), today)
    if forecast:
        ForecastingAgent().run(case, forecast[0], forecast[1], today)
        ValidationAgent().run(case, today)
    ContradictionAuditorAgent(reg).run(case)
    return ChiefSynthesisAgent(provider).run(case)

