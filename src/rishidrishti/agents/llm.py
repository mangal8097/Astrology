"""LLM abstraction: local (Ollama-compatible), remote (OpenAI-compatible HTTP), or none.

The LLM is used ONLY to phrase an explanation from a closed bundle of already-computed facts. It is
never asked for astronomy or citations. `verify_grounded` rejects any output that introduces a number
(longitude, date, degree, count) that does not appear in the facts, or that cites a rule/source id
not in the facts - so a hallucinated coordinate or citation cannot reach a report.

Providers:
  TemplateProvider   deterministic, no network, default; produces plain structured prose.
  OllamaProvider     POST {base}/api/generate  (local; base default http://localhost:11434)
  OpenAICompatProvider  POST {base}/v1/chat/completions (any compatible server, cloud or local)
Network providers are TESTED HERE ONLY AGAINST MOCK TRANSPORTS; no live model was contacted.
Privacy: callers must pass only the facts bundle (no names/emails); `redact` strips obvious PII keys.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Protocol

PII_KEYS = {"name", "email", "phone", "address", "label", "birth_place", "place"}
_NUM = re.compile(r"-?\d+(?:\.\d+)?")
_ID = re.compile(r"\b[a-z_]+\.[a-z0-9_]+\.v\d+\b")  # rule ids like yoga.gaja_kesari.v1


class LLMError(RuntimeError):
    pass


class UngroundedOutput(LLMError):
    pass


class Provider(Protocol):
    name: str

    def complete(self, system: str, prompt: str) -> str: ...


def redact(obj):
    """Recursively drop PII-like keys before anything leaves the process."""
    if isinstance(obj, dict):
        return {k: redact(v) for k, v in obj.items() if k.lower() not in PII_KEYS}
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    return obj


def _numbers_in(obj) -> set[str]:
    out: set[str] = set()

    def walk(x):
        if isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list | tuple):
            for v in x:
                walk(v)
        elif isinstance(x, bool):
            return
        elif isinstance(x, int | float):
            out.add(_norm(str(x)))
            if isinstance(x, float):
                for nd in (0, 1, 2, 3):
                    out.add(_norm(f"{x:.{nd}f}"))
        elif isinstance(x, str):
            out.update(_norm(n) for n in _NUM.findall(x))

    walk(obj)
    return out


def _norm(s: str) -> str:
    try:
        f = float(s)
    except ValueError:
        return s
    return str(int(f)) if f == int(f) else repr(round(f, 6)).rstrip("0").rstrip(".")


def verify_grounded(text: str, facts: dict, allowed_small_ints: int = 12) -> None:
    """Raise UngroundedOutput if `text` has numbers or rule ids absent from `facts`.

    Small integers up to `allowed_small_ints` (e.g. list numbering, 'house 7' phrasing) are tolerated
    only when they also appear in facts; this default is deliberately strict - extra ints are rejected
    unless present in the bundle.
    """
    known = _numbers_in(facts)
    known_ids = set(_ID.findall(json.dumps(facts)))
    stray = set(_ID.findall(text)) - known_ids
    if stray:
        raise UngroundedOutput(f"rule/source ids not present in the facts: {sorted(stray)}")
    # Known ids contain version digits (e.g. '.v1'); remove them so they are not scanned as numbers.
    scrubbed = _ID.sub(" ", text)
    bad = [n for n in (_norm(m) for m in _NUM.findall(scrubbed)) if n not in known]
    if bad:
        raise UngroundedOutput(f"numbers not present in the computed facts: {sorted(set(bad))[:8]}")


class TemplateProvider:
    name = "template"

    def complete(self, system: str, prompt: str) -> str:
        # `prompt` is a JSON facts bundle; render a plain, deterministic summary.
        facts = json.loads(prompt)
        lines = [f"{k}: {v}" for k, v in facts.items() if isinstance(v, str | int | float)]
        return "Summary (template, no language model): " + "; ".join(lines)


class OllamaProvider:
    name = "ollama"

    def __init__(self, model: str, base_url: str = "http://localhost:11434",
                 transport: Callable[[str, dict], dict] | None = None, timeout: float = 60.0) -> None:
        self.model, self.base, self.timeout = model, base_url.rstrip("/"), timeout
        self._post = transport or self._http_post

    def _http_post(self, url: str, body: dict) -> dict:
        import httpx

        r = httpx.post(url, json=body, timeout=self.timeout)
        r.raise_for_status()
        return r.json()

    def complete(self, system: str, prompt: str) -> str:
        try:
            out = self._post(f"{self.base}/api/generate",
                             {"model": self.model, "system": system, "prompt": prompt, "stream": False,
                              "options": {"temperature": 0}})
        except Exception as e:  # network/HTTP: surface uniformly
            raise LLMError(f"ollama request failed: {e}") from e
        if "response" not in out:
            raise LLMError("ollama reply missing 'response'")
        return out["response"]


class OpenAICompatProvider:
    name = "openai_compat"

    def __init__(self, model: str, base_url: str, api_key: str | None = None,
                 transport: Callable[[str, dict, dict], dict] | None = None, timeout: float = 60.0) -> None:
        self.model, self.base, self.key, self.timeout = model, base_url.rstrip("/"), api_key, timeout
        self._post = transport or self._http_post

    def _http_post(self, url: str, body: dict, headers: dict) -> dict:
        import httpx

        r = httpx.post(url, json=body, headers=headers, timeout=self.timeout)
        r.raise_for_status()
        return r.json()

    def complete(self, system: str, prompt: str) -> str:
        headers = {"Authorization": f"Bearer {self.key}"} if self.key else {}
        try:
            out = self._post(f"{self.base}/v1/chat/completions", {
                "model": self.model, "temperature": 0,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]},
                headers)
            return out["choices"][0]["message"]["content"]
        except LLMError:
            raise
        except Exception as e:
            raise LLMError(f"chat completion failed: {e}") from e


SYSTEM_PROMPT = (
    "You explain precomputed Jyotisha chart facts in plain language. Use ONLY the JSON facts given. "
    "Do not compute or estimate any planetary position, date or number. Do not add citations, "
    "rule ids or scripture that are not in the facts. Use conditional language ('within this "
    "interpretive framework'). Never predict death, serious illness, accidents, divorce, pregnancy "
    "or financial ruin. Never state probabilities."
)


def explain(provider: Provider, facts: dict, *, fallback: Provider | None = None) -> tuple[str, str]:
    """Return (text, provider_name_used). Output is grounded-checked; on failure falls back to the
    deterministic template (never returns unverified model prose)."""
    safe = redact(facts)
    try:
        text = provider.complete(SYSTEM_PROMPT, json.dumps(safe, sort_keys=True))
        verify_grounded(text, safe)
        return text, provider.name
    except LLMError:
        fb = fallback or TemplateProvider()
        text = fb.complete(SYSTEM_PROMPT, json.dumps(safe, sort_keys=True))
        return text, f"{fb.name} (fallback from {provider.name})"
