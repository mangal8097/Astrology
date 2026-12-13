"""Retrospective analysis demo on a SYNTHETIC person. Usage: python scripts/smoke_events.py

The birth data and events below are invented for demonstration; they are not a real person.
"""
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from rishidrishti.analysis.events import LifeEvent
from rishidrishti.analysis.retrospective import analyse_event, summarise
from rishidrishti.chart.builder import build_chart

chart = build_chart(datetime(1990, 6, 15, 12, 0), 28.6139, 77.2090, tz_name="Asia/Kolkata")
events = [
    LifeEvent(id="e1", category="employment_change", description="synthetic", start=date(2013, 7, 1)),
    LifeEvent(id="e2", category="marriage_or_relationship", description="synthetic", start=date(2017, 2, 10)),
    LifeEvent(id="e3", category="relocation", description="synthetic", start=date(2019, 9, 1), end=date(2019, 9, 30),
              date_certainty="month"),
]
res = [analyse_event(chart, e, date(2008, 6, 15), date(2024, 6, 15), control_interval_days=30) for e in events]
for a in res:
    print(f"\n{a.event_id} {a.category} on {a.event_date_used}: score {a.score}/{a.max_score}, "
          f"control mean {a.control_scores_mean:.2f}, share of ordinary dates >= this: {a.share_control_at_or_above:.2f}")
    for r in a.readings:
        print(f"   [{'x' if r.value else ' '}] {r.key}  (true on {r.base_rate:.0%} of ordinary dates)")
print("\n", summarise(res))
