"""Synthetic people for testing the validator itself.

NULL generator: event dates are uniform random - by construction no relationship to any chart.
PLANTED generator: event dates are drawn preferentially from dates where a chosen indicator score
is high, with known strength. The validator MUST find nothing in the first and SHOULD detect the
second; both are tested. Charts are built from random synthetic birth data (no real people).
"""
from __future__ import annotations

import random
from datetime import date, datetime, timedelta

from ..analysis import indicators as I
from ..analysis.events import LifeEvent
from ..analysis.retrospective import date_to_jd
from ..chart.builder import build_chart
from .lab import Person


def random_birth(rng: random.Random) -> tuple[datetime, float, float]:
    d = date(1960, 1, 1) + timedelta(days=rng.randrange(365 * 40))
    t = datetime(d.year, d.month, d.day, rng.randrange(24), rng.randrange(60))
    return t, rng.uniform(8.0, 32.0), rng.uniform(70.0, 88.0)  # roughly India-like lat/lon


def make_person(pid: str, category: str, n_events: int, seed: int, planted_strength: float = 0.0,
                n_candidate_days: int = 600) -> Person:
    """planted_strength in [0,1]: probability that each event is drawn from the top-scoring
    candidate dates instead of uniformly. 0.0 => pure null."""
    rng = random.Random(seed)
    local, lat, lon = random_birth(rng)
    chart = build_chart(local, lat, lon, utc_offset_hours=5.5)
    start = date(local.year + 20, local.month, min(local.day, 28))
    end = start + timedelta(days=365 * 12)
    span = (end - start).days
    events: list[LifeEvent] = []
    pool: list[date] = []
    if planted_strength > 0:
        cands = [start + timedelta(days=rng.randrange(span)) for _ in range(n_candidate_days)]
        scored = sorted(cands, key=lambda d: -I.score(I.indicators_on(chart, category, date_to_jd(d))))
        pool = scored[: max(n_events * 3, 30)]
    used: set[date] = set()
    while len(events) < n_events:
        if planted_strength > 0 and rng.random() < planted_strength:
            d = rng.choice(pool)
        else:
            d = start + timedelta(days=rng.randrange(span))
        if any(abs((d - u).days) < 45 for u in used):
            continue
        used.add(d)
        events.append(LifeEvent(id=f"{pid}-{len(events)}", category=category,
                                description="synthetic", start=d))
    return Person(pid=pid, chart=chart, events=tuple(events), window_start=start, window_end=end)
