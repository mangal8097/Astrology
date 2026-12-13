"""Generate sample inputs/outputs from the real code (so docs cannot drift from behaviour).

Writes samples/*.json. Synthetic people only. Usage: python scripts/make_samples.py
"""
import json
import sys
from datetime import date, datetime
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))
from rishidrishti.agents.orchestrator import BirthRequest, run_pipeline
from rishidrishti.analysis.events import LifeEvent
from rishidrishti.chart.builder import build_chart
from rishidrishti.validation.lab import run_lab
from rishidrishti.validation.synthetic import make_person

out = root / "samples"
out.mkdir(exist_ok=True)


def dump(name, obj):
    (out / name).write_text(json.dumps(obj, indent=2, default=str, ensure_ascii=False), encoding="utf-8")
    print("wrote", name)


# 1. Natal chart at J2000 (a date whose planetary positions can be checked in any ephemeris)
c = build_chart(datetime(2000, 1, 1, 12), 28.6139, 77.2090, utc_offset_hours=0.0)
dump("natal_chart_j2000_delhi.json", {
    "input": {"utc": "2000-01-01T12:00:00Z", "lat": 28.6139, "lon": 77.2090, "ayanamsha": "lahiri",
              "nodes": "mean", "houses": "whole_sign"},
    "expected_checkable_values": {
        "sun_sidereal_deg": round(c.planets["sun"].position.sidereal_lon, 4),
        "moon_nakshatra": c.panchanga["nakshatra"], "ayanamsha_deg": round(c.provenance.ayanamsha_value_deg, 6),
        "note": "Tropical longitudes match NASA/JPL Horizons to <0.5 arcsec (tests/test_ephemeris_vs_horizons.py)."},
    "chart": c.model_dump(mode="json", exclude={"mahadashas"})})

# 2. Retrospective analysis on a SYNTHETIC person
events = [LifeEvent(id="s1", category="employment_change", description="synthetic", start=date(2013, 7, 1)),
          LifeEvent(id="s2", category="travel", description="synthetic", start=date(2016, 3, 10))]
r = run_pipeline(BirthRequest(local=datetime(1990, 6, 15, 12), lat=28.6139, lon=77.2090, tz_name="Asia/Kolkata"),
                 events=events, today=date(2026, 12, 13))
dump("sample_retrospective_analysis.json", {"synthetic_person": True, "historical": r["historical"],
                                            "audit": r["audit"], "narrative": r["narrative"]})

# 3. Prospective forecast (not logged)
f = run_pipeline(BirthRequest(local=datetime(1990, 6, 15, 12), lat=28.6139, lon=77.2090, tz_name="Asia/Kolkata"),
                 forecast=("travel", "6m"), today=date(2026, 12, 13))
dump("sample_prospective_forecast.json", {"synthetic_person": True, "forecast": f["forecast"],
                                          "validation": f["validation"]})

# 4. Validation-lab calibration on synthetic data (null and planted)
null = run_lab([make_person(f"n{i}", "travel", 10, seed=900 + i) for i in range(8)], n_controls=40, n_perm=400, seed=1)
planted = run_lab([make_person(f"p{i}", "travel", 12, seed=950 + i, planted_strength=0.85) for i in range(4)],
                  n_controls=50, n_perm=600, seed=2)
dump("sample_validation_lab.json", {
    "null_people": {k: v for k, v in null.model_dump(mode="json").items() if k != "results"},
    "planted_effect_people": {k: v for k, v in planted.model_dump(mode="json").items() if k != "results"},
    "meaning": "On pure-noise people nothing survives correction; with a planted effect the lab finds it. "
               "This validates the VALIDATOR, not astrology."})
