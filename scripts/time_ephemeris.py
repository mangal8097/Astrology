"""Timing probe used to pick scan step sizes. Usage: python scripts/time_ephemeris.py"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from rishidrishti.astronomy.ephemeris import compute_all, compute_body

compute_body("saturn", 2451545.0)  # warm up (kernel load)
t = time.perf_counter()
for i in range(200):
    compute_body("saturn", 2451545.0 + i)
print("compute_body per call ms:", (time.perf_counter() - t) / 200 * 1000)
t = time.perf_counter()
for i in range(50):
    compute_all(2451545.0 + i)
print("compute_all per call ms:", (time.perf_counter() - t) / 50 * 1000)
