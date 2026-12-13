"""Run the seed rules on a sample chart and print the reasoning trace. Usage: python scripts/smoke_rules.py"""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from rishidrishti.chart.builder import build_chart
from rishidrishti.rules.engine import load_seed_registry, run_rules


def show(node, depth=0):
    mark = {True: "T", False: "F", None: "?"}[node.result]
    print("  " * depth + f"[{mark}] {node.op}: {node.detail}")
    for c in node.children:
        show(c, depth + 1)


# Default: J2000 noon UTC at Delhi (Moon in Libra, Jupiter in Aries = 7th from Moon).
# Pass "1990" for the 1990-06-15 Delhi chart, where none of the four seed rules fire.
if len(sys.argv) > 1 and sys.argv[1] == "1990":
    chart = build_chart(datetime(1990, 6, 15, 12, 0), 28.6139, 77.2090, tz_name="Asia/Kolkata")
else:
    chart = build_chart(datetime(2000, 1, 1, 12, 0), 28.6139, 77.2090, utc_offset_hours=0.0)
reg = load_seed_registry()
rep = run_rules(reg, chart)
print("registry:", reg.verification_summary())
for r in rep.fired:
    print(f"\nFIRED {r.rule_id}  exceptions={r.triggered_exceptions}")
    show(r.trace)
print("\nnot fired:", rep.not_fired)
print("conflicts:", [(c.kind, c.rule_ids) for c in rep.conflicts])
print("unverified sources behind fired rules:", rep.unverified_sources_in_fired)
print(rep.disclaimer)
