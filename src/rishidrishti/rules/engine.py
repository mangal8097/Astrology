"""Run a registry of rules over a chart and report simultaneous / conflicting indications.

The engine never merges rules into a verdict. It returns what fired, what was undecidable,
which declared tensions are both active, and opposing valences within a domain - leaving the
weighing to the reader (spec 2.D: 'multiple simultaneous and conflicting indications').
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from ..chart.builder import Chart
from ..knowledge.models import Verification
from ..knowledge.registry import Registry
from .evaluator import ChartFacts, RuleResult, evaluate_rule
from .schema import Valence


class Conflict(BaseModel):
    model_config = ConfigDict(frozen=True)
    kind: str  # 'declared' | 'opposing_valence_same_domain'
    rule_ids: tuple[str, str]
    note: str


class EngineReport(BaseModel):
    model_config = ConfigDict(frozen=True)
    fired: list[RuleResult]
    not_fired: list[str]
    undecidable: list[str]
    conflicts: list[Conflict]
    unverified_sources_in_fired: list[str]
    disclaimer: str = ("A rule 'firing' means only that its stated preconditions hold in this chart "
                       "under the chosen conventions. It is not a prediction, and no rule here has "
                       "been empirically validated unless evidence_status says so.")


def run_rules(registry: Registry, chart: Chart, at_jd: float | None = None) -> EngineReport:
    facts = ChartFacts.from_chart(chart, at_jd)
    fired: list[RuleResult] = []
    not_fired: list[str] = []
    undecidable: list[str] = []
    for rid in sorted(registry.rules):
        res = evaluate_rule(registry.rules[rid], facts)
        if res.fired is True:
            fired.append(res)
        elif res.fired is False:
            not_fired.append(rid)
        else:
            undecidable.append(rid)

    # A fired rule whose exception triggered is still reported; the exception is listed on it.
    active = {r.rule_id for r in fired}
    conflicts: list[Conflict] = []
    seen: set[frozenset[str]] = set()
    for rid in sorted(active):
        for other in registry.rules[rid].contradicts:
            key = frozenset((rid, other))
            if other in active and key not in seen:
                seen.add(key)
                a, b = sorted(key)
                conflicts.append(Conflict(kind="declared", rule_ids=(a, b),
                                          note="rules declared in tension are both active"))
    by_domain: dict[str, list[str]] = {}
    for rid in sorted(active):
        by_domain.setdefault(registry.rules[rid].domain, []).append(rid)
    for domain, ids in by_domain.items():
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                va, vb = registry.rules[a].valence, registry.rules[b].valence
                key = frozenset((a, b))
                if {va, vb} == {Valence.FAVOURABLE, Valence.UNFAVOURABLE} and key not in seen:
                    seen.add(key)
                    conflicts.append(Conflict(kind="opposing_valence_same_domain",
                                              rule_ids=(a, b), note=f"domain '{domain}'"))

    unverified = sorted({
        c.source_id for r in fired for c in registry.rules[r.rule_id].citations
        if c.verification is not Verification.VERIFIED})
    return EngineReport(fired=fired, not_fired=not_fired, undecidable=undecidable,
                        conflicts=conflicts, unverified_sources_in_fired=unverified)


def load_seed_registry() -> Registry:
    from pathlib import Path

    reg = Registry()
    reg.load_json(Path(__file__).resolve().parents[1] / "knowledge" / "data" / "seed_rules.json")
    return reg
