"""Print a sample chart (manual inspection aid). Usage: python scripts/smoke_chart.py  (not -I: isolated mode hides user-site tzdata)"""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from rishidrishti.chart.builder import birth_time_sweep, build_chart

c = build_chart(datetime(1990, 6, 15, 12, 0), 28.6139, 77.2090, tz_name="Asia/Kolkata")
print("lagna", c.lagna_rashi, round(c.lagna_sidereal, 3), "warnings", c.warnings)
for n, p in c.planets.items():
    print(f"{n:8s} r{p.position.rashi_index:2d} {p.position.degree_in_rashi:6.2f} h{p.house:2d} "
          f"{p.dignity:22s} comb={p.combust} D9={p.varga_rashis['D9']} R={p.position.retrograde}")
print(c.panchanga)
for m in c.mahadashas[:3]:
    print(m.lord, round(m.start_jd, 1), round(m.end_jd, 1))
s = birth_time_sweep(datetime(1990, 6, 15, 12, 0), 28.6139, 77.2090, plus_minus_minutes=20,
                     step_minutes=5, tz_name="Asia/Kolkata", eval_jd_offset_days=365.25 * 30)
print(s.stable)
