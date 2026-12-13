"""Generate a questionnaire for a SYNTHETIC chart and show its structure. Usage: python scripts/try_questionnaire.py"""
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from rishidrishti.chart.builder import build_chart
from rishidrishti.validation import questionnaire as Q

chart = build_chart(datetime(1990, 6, 15, 12), 28.6139, 77.2090, tz_name="Asia/Kolkata")
cats = ["employment_change", "travel", "relocation", "property", "marriage_or_relationship"]
q, key, warns = Q.generate(chart, date(2026, 12, 13), cats, seed=42)
print("items:", len(q.items), "pairs:", len(key.pairs), "repeats:", len(key.repeats), "warnings:", warns)
print("design:", {k: (int(v["n_pairs"]), round(v["mean_score_gap"], 2)) for k, v in key.design.items()})
print("critical table (discordant pairs d -> min favouring count, share):")
for d, k, share in Q.critical_table():
    print(f"   d={d:>2}: need {k} ({share:.0%})")
print("first 3 public items:")
for it in q.items[:3]:
    print("  ", it.id, it.category, it.window_start, "->", it.window_end)
blob = q.model_dump_json()
print("public file reveals arms?", any(p.high_item in blob and "high" in blob for p in key.pairs[:1]), "| mentions 'high_score':", "high_score" in blob)
