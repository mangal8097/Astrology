"""Calibration check of the validation lab on synthetic people. Usage: python scripts/check_validator.py"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from rishidrishti.validation.lab import run_lab
from rishidrishti.validation.synthetic import make_person

t = time.time()
null = [make_person(f"n{i}", "employment_change", 12, seed=100 + i) for i in range(30)]
print(f"built 30 null people in {time.time()-t:.0f}s")
t = time.time()
rep = run_lab(null, n_controls=80, n_perm=1500, seed=7)
print(f"NULL: tested={rep.n_hypotheses_tested} p<.05={rep.n_below_p05_uncorrected} "
      f"(expect ~{rep.expected_below_p05_by_chance:.1f}) holm={rep.n_significant_holm} "
      f"bh={rep.n_significant_bh}  [{time.time()-t:.0f}s]")
ps = sorted(r.p_value for r in rep.results)
print("  p-value deciles:", [round(ps[int(q * (len(ps) - 1))], 2) for q in (0, .1, .25, .5, .75, .9, 1)])
print("  verdict:", rep.verdict)

t = time.time()
planted = [make_person(f"p{i}", "employment_change", 12, seed=500 + i, planted_strength=0.8) for i in range(10)]
rep2 = run_lab(planted, n_controls=80, n_perm=1500, seed=9)
print(f"PLANTED(0.8): tested={rep2.n_hypotheses_tested} p<.05={rep2.n_below_p05_uncorrected} "
      f"holm={rep2.n_significant_holm} bh={rep2.n_significant_bh}  [{time.time()-t:.0f}s]")
print("  mean diff:", round(sum(r.observed_diff for r in rep2.results) / len(rep2.results), 3))
print("  verdict:", rep2.verdict)
