"""Larger null run to estimate the false-positive rate. Usage: python scripts/check_validator_null_large.py [n]"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from rishidrishti.validation import stats
from rishidrishti.validation.lab import run_lab
from rishidrishti.validation.synthetic import make_person

n = int(sys.argv[1]) if len(sys.argv) > 1 else 150
t = time.time()
cats = ["employment_change", "marriage_or_relationship", "relocation", "property", "travel"]
people = [make_person(f"n{i}", cats[i % 5], 10, seed=2000 + i) for i in range(n)]
rep = run_lab(people, n_controls=60, n_perm=600, seed=3)
ps = [r.p_value for r in rep.results]
k = sum(p < 0.05 for p in ps)
lo, hi = stats.clopper_pearson(k, len(ps))
print(f"n={len(ps)} tests, p<.05: {k} = {k/len(ps):.3f}, exact 95% CI [{lo:.3f}, {hi:.3f}]  (nominal 0.05)")
print(f"p<.10: {sum(p < .10 for p in ps)/len(ps):.3f}  p<.25: {sum(p < .25 for p in ps)/len(ps):.3f}  "
      f"(nominal .10 / .25);  holm={rep.n_significant_holm} bh={rep.n_significant_bh}   [{time.time()-t:.0f}s]")
