"""Statistical primitives for the validation laboratory. Pure, dependency-light, deterministic.

Every function has a documented definition. Randomised procedures take an explicit seed.
"""
from __future__ import annotations

import math
import random
from collections.abc import Callable, Sequence


# ------------------------------------------------------------------ multiple-comparison control
def holm_bonferroni(pvals: Sequence[float], alpha: float = 0.05) -> list[bool]:
    """Holm step-down procedure (controls family-wise error rate at `alpha`).

    Sort p ascending; reject p_(i) while p_(i) <= alpha / (m - i + 1); stop at the first failure.
    """
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    reject = [False] * m
    for rank, idx in enumerate(order):
        if pvals[idx] <= alpha / (m - rank):
            reject[idx] = True
        else:
            break
    return reject


def benjamini_hochberg(pvals: Sequence[float], q: float = 0.05) -> list[bool]:
    """Benjamini-Hochberg step-up (controls false discovery rate at `q`, independent/PRDS tests).

    Find the largest k with p_(k) <= k*q/m; reject all with rank <= k.
    """
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    k = 0
    for rank, idx in enumerate(order, start=1):
        if pvals[idx] <= rank * q / m:
            k = rank
    reject = [False] * m
    for idx in order[:k]:
        reject[idx] = True
    return reject


# ------------------------------------------------------------------ permutation / exact tests
def permutation_pvalue(stat_fn: Callable[[list[int], list[int]], float], a: Sequence[int],
                       b: Sequence[int], n_perm: int = 5000, seed: int = 0) -> tuple[float, float]:
    """Two-sample permutation test, one-sided (a larger than b). Returns (observed, p).

    p = (1 + #{perm stat >= observed}) / (1 + n_perm)  (the +1 correction keeps p > 0 and valid).
    """
    rng = random.Random(seed)
    pooled = list(a) + list(b)
    na = len(a)
    obs = stat_fn(list(a), list(b))
    ge = 0
    for _ in range(n_perm):
        rng.shuffle(pooled)
        if stat_fn(pooled[:na], pooled[na:]) >= obs - 1e-12:
            ge += 1
    return obs, (1 + ge) / (1 + n_perm)


def mean_diff(a: list[int], b: list[int]) -> float:
    return sum(a) / len(a) - sum(b) / len(b)


def binomial_sf(k: int, n: int, p: float) -> float:
    """P(X >= k) for X ~ Binomial(n, p), exact summation in log space."""
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    if p <= 0.0:
        return 0.0
    if p >= 1.0:
        return 1.0
    lp, lq = math.log(p), math.log1p(-p)
    total = 0.0
    for i in range(k, n + 1):
        total += math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
                          + i * lp + (n - i) * lq)
    return min(1.0, total)


def clopper_pearson(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """Exact (Clopper-Pearson) two-sided CI for a binomial proportion, by bisection on binomial_sf."""
    if n == 0:
        return (0.0, 1.0)

    def bisect(f, lo=0.0, hi=1.0):
        for _ in range(80):
            mid = (lo + hi) / 2
            if f(mid):
                hi = mid
            else:
                lo = mid
        return (lo + hi) / 2

    lower = 0.0 if k == 0 else bisect(lambda p: binomial_sf(k, n, p) >= alpha / 2)
    upper = 1.0 if k == n else bisect(lambda p: binomial_sf(k + 1, n, p) >= 1 - alpha / 2)
    return lower, upper


# ------------------------------------------------------------------ probabilistic scoring
def brier_score(probs: Sequence[float], outcomes: Sequence[int]) -> float:
    """Mean squared error between predicted probability and 0/1 outcome. Lower is better."""
    if len(probs) != len(outcomes) or not probs:
        raise ValueError("need equal-length, non-empty sequences")
    if any(not 0.0 <= p <= 1.0 for p in probs):
        raise ValueError("probabilities must lie in [0,1]")
    return sum((p - o) ** 2 for p, o in zip(probs, outcomes, strict=True)) / len(probs)


def log_loss(probs: Sequence[float], outcomes: Sequence[int], eps: float = 1e-15) -> float:
    if len(probs) != len(outcomes) or not probs:
        raise ValueError("need equal-length, non-empty sequences")
    total = 0.0
    for p, o in zip(probs, outcomes, strict=True):
        p = min(max(p, eps), 1 - eps)
        total += -(o * math.log(p) + (1 - o) * math.log(1 - p))
    return total / len(probs)


def calibration_bins(probs: Sequence[float], outcomes: Sequence[int], n_bins: int = 5
                     ) -> list[tuple[float, float, int]]:
    """(mean predicted, observed frequency, count) per equal-width bin; empty bins omitted."""
    bins: list[list[tuple[float, int]]] = [[] for _ in range(n_bins)]
    for p, o in zip(probs, outcomes, strict=True):
        bins[min(int(p * n_bins), n_bins - 1)].append((p, o))
    return [(sum(p for p, _ in b) / len(b), sum(o for _, o in b) / len(b), len(b)) for b in bins if b]


def brier_skill_vs_base_rate(probs: Sequence[float], outcomes: Sequence[int],
                             base_rate: float) -> float:
    """1 - BS_model / BS_reference where the reference always predicts `base_rate`.
    > 0 means the model beats the constant base-rate forecast; <= 0 means it does not."""
    ref = brier_score([base_rate] * len(outcomes), outcomes)
    if ref == 0:
        raise ValueError("reference Brier score is zero (degenerate outcomes)")
    return 1.0 - brier_score(probs, outcomes) / ref


# ------------------------------------------------------------------ power
def minimum_detectable_effect_binomial(n: int, p0: float, alpha: float = 0.05,
                                       power: float = 0.8) -> float | None:
    """Smallest true hit rate p1 > p0 detectable with the given power by a one-sided exact binomial
    test at `alpha`, for n independent trials. None if no p1 < 1 achieves that power."""
    # critical count: smallest k with P(X>=k | p0) <= alpha
    k_crit = next((k for k in range(n + 1) if binomial_sf(k, n, p0) <= alpha), None)
    if k_crit is None:
        return None
    for i in range(1, 1000):
        p1 = p0 + (1 - p0) * i / 1000
        if binomial_sf(k_crit, n, p1) >= power:
            return p1
    return None
