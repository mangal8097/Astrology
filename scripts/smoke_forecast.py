"""Make and register a prospective forecast for a SYNTHETIC chart. Usage: python scripts/smoke_forecast.py [logpath]

Writes to an append-only log; refuses if the window has already begun. Synthetic birth data only.
"""
import sys
from datetime import UTC, date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from rishidrishti.analysis.events import RecordLog
from rishidrishti.chart.builder import build_chart
from rishidrishti.forecast.engine import make_forecast, register_forecast

chart = build_chart(datetime(1990, 6, 15, 12, 0), 28.6139, 77.2090, tz_name="Asia/Kolkata")
today = datetime.now(UTC).date() if len(sys.argv) < 3 else date.fromisoformat(sys.argv[2])
f = make_forecast(chart, "employment_change", "6m", today, sample_every_days=7)
print(f.narrative, "\n")
print("confidence (qualitative):", f.confidence)
print("window:", f.window.start, "->", f.window.end, "| samples:", f.window.n_samples)
print("mean score", round(f.window.mean_score, 2), "vs own baseline", round(f.window.baseline_mean_score, 2),
      f"(of {f.window.max_score}); peak {f.window.peak_score}")
print("\nSupporting at strongest point:")
for s in f.window.supporting:
    print("  +", s)
print("Not active at strongest point:")
for s in f.window.opposing:
    print("  -", s)
print("\nAlternatives:")
for a in f.alternative_outcomes:
    print("  *", a)
print("\nCriteria:", f.observable_criteria)
print("Follow-up date:", f.follow_up_date)
print("\nLimitations:")
for l in f.limitations:
    print("  !", l)
if len(sys.argv) > 1:
    log = RecordLog(sys.argv[1])
    print("\nlogged, entry hash:", register_forecast(log, f))
