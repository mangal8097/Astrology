"""Registry of sources and rules with cross-record integrity checks, plus keyword retrieval.

Retrieval is lexical (TF-IDF-style scoring over rule text and citation text) so it is
deterministic, dependency-free and testable. A dense-vector index is PLANNED; it must not be
used to *invent* citations - retrieval only ever returns records that exist in the registry.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

from ..rules.schema import Rule
from .models import Source, Verification


class RegistryError(ValueError):
    pass


_TOKEN = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


class Registry:
    def __init__(self) -> None:
        self.sources: dict[str, Source] = {}
        self.rules: dict[str, Rule] = {}

    # -------------------------------------------------- loading / validation
    def add_source(self, s: Source) -> None:
        if s.id in self.sources:
            raise RegistryError(f"duplicate source id '{s.id}'")
        self.sources[s.id] = s

    def add_rule(self, r: Rule) -> None:
        if r.id in self.rules:
            raise RegistryError(f"duplicate rule id '{r.id}'")
        if not r.citations:
            raise RegistryError(f"rule '{r.id}' has no citation (use an explicit unverified one)")
        for c in r.citations:
            src = self.sources.get(c.source_id)
            if src is None:
                raise RegistryError(f"rule '{r.id}' cites unknown source '{c.source_id}'")
            if c.verification is Verification.VERIFIED and src.verification is not Verification.VERIFIED:
                raise RegistryError(
                    f"rule '{r.id}': verified citation points to unverified source '{src.id}'")
        self.rules[r.id] = r

    def validate_conflicts(self) -> None:
        for r in self.rules.values():
            for other in r.contradicts:
                if other not in self.rules:
                    raise RegistryError(f"rule '{r.id}' declares conflict with unknown rule '{other}'")

    def load_json(self, path: Path) -> None:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        for s in data.get("sources", []):
            self.add_source(Source.model_validate(s))
        for r in data.get("rules", []):
            self.add_rule(Rule.model_validate(r))
        self.validate_conflicts()

    # -------------------------------------------------- reporting
    def verification_summary(self) -> dict[str, int]:
        verified = sum(1 for r in self.rules.values()
                       if any(c.verification is Verification.VERIFIED for c in r.citations))
        return {"rules": len(self.rules), "rules_with_verified_citation": verified,
                "rules_unverified": len(self.rules) - verified, "sources": len(self.sources),
                "sources_verified": sum(s.verification is Verification.VERIFIED
                                        for s in self.sources.values())}

    # -------------------------------------------------- retrieval
    def _doc_text(self, r: Rule) -> str:
        # `notes` (caveats, provenance remarks) is deliberately NOT indexed: with length normalisation
        # it would rank a rule LOWER the more carefully it is documented.
        parts = [r.name, r.domain, r.interpretation]
        for c in r.citations:
            parts += [c.transliteration or "", c.literal_translation or "",
                      c.interpretive_translation or "", self.sources[c.source_id].title]
        return " ".join(parts)

    def search(self, query: str, k: int = 5, verified_only: bool = False) -> list[tuple[Rule, float]]:
        docs = {rid: Counter(_tokens(self._doc_text(r))) for rid, r in self.rules.items()
                if not verified_only
                or any(c.verification is Verification.VERIFIED for c in r.citations)}
        if not docs:
            return []
        n = len(docs)
        df = Counter(t for d in docs.values() for t in d)
        scores = []
        for rid, d in docs.items():
            length = sum(d.values()) or 1
            s = sum((d[t] / length) * (math.log((1 + n) / (1 + df[t])) + 1.0)
                    for t in set(_tokens(query)) if t in d)
            if s > 0:
                scores.append((self.rules[rid], s))
        return sorted(scores, key=lambda x: (-x[1], x[0].id))[:k]
