"""Blinded, matched-pair incident questionnaire ("was this statement correct for you?").

DESIGN (every choice below exists to remove a specific way of fooling ourselves):
  * Each item is a concrete, checkable statement about a dated window of the person's OWN past, e.g.
    "You started a new job ... in this period". The user answers Correct / Not correct / Unsure.
  * BLINDING: statements are identical in form for every window. The questionnaire file contains no
    information about which windows the chart marked as 'high' or 'low' - that lives only in a sealed
    key. The user cannot be primed, and cannot (even unconsciously) be generous to "predicted" windows.
  * MATCHED PAIRS: the life is cut into blocks of consecutive windows (default ~16 months). In each
    block the window the fixed indicator set scores HIGHEST and the one it scores LOWEST are asked
    about. Both members of a pair are the same age and life stage, so age-related event rates
    (people change jobs at 25 more than at 55) cannot masquerade as a chart effect.
  * PRE-REGISTRATION: arms are fixed by the chart before any answer exists. A SHA-256 commitment to the
    sealed key is printed inside the questionnaire; at scoring time the key must hash to it, so the
    arms cannot be changed after the answers are seen. The key file is also encrypted, with the
    decryption key stored separately (honour-system deterrent against peeking).
  * ONE primary test, fixed in advance: pooled one-sided exact sign test over discordant pairs. Per
    category results are secondary and Holm-corrected.
  * RECALL CHECK: a few items are asked twice, far apart; low agreement flags unreliable memory.
  * 'Unsure' is allowed (guessing adds noise); differential 'unsure' between arms is reported.

WHAT THIS CANNOT DO: it tests whether a fixed convention-based indicator set separates windows with
more reported incidents from matched windows with fewer, in the answers of the people tested. It cannot
show causation, cannot validate classical rules, and a single person gives little statistical power.
"""
from __future__ import annotations

import hashlib
import json
import random
import secrets
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from cryptography.fernet import Fernet, InvalidToken
from pydantic import BaseModel, ConfigDict

from ..analysis import indicators as I
from ..analysis.retrospective import date_to_jd
from ..chart.builder import Chart
from . import stats

PROTOCOL_VERSION = "1.0"
Answer = Literal["correct", "not_correct", "unsure"]

# One concrete, documentable statement per category. No sensitive-topic categories exist here
# (nothing about death, illness, accidents, divorce, pregnancy or financial ruin).
STATEMENTS: dict[str, str] = {
    "employment_change": (
        "You started a new job, changed employer, or moved into a clearly different role in this "
        "period (an offer letter, contract, payslip or work email would show it)."),
    "education": (
        "You began or completed a formal course, qualification or major examination in this period "
        "(an enrolment record, certificate or result would show it)."),
    "marriage_or_relationship": (
        "A major relationship milestone happened in this period: an engagement, a wedding, or the "
        "start of a committed partnership (a photo, message or document would show it)."),
    "relocation": (
        "You moved your main residence to a different home, city or country in this period "
        "(a lease, address change or utility bill would show it)."),
    "travel": (
        "You began a trip abroad in this period, outside the country you live in (a ticket, "
        "booking or passport stamp would show it)."),
    "property": (
        "You bought, sold or took legal ownership of property or a vehicle in this period "
        "(a deed, registration or invoice would show it)."),
    "financial_gain": (
        "You received a financial gain clearly larger than your usual monthly income in this period, "
        "such as a bonus, sale proceeds or a prize (a bank record would show it)."),
}

INSTRUCTIONS = [
    ("Answer from records (documents, messages, photos, bank or calendar entries) wherever you can. "
    "If you cannot verify a statement, choose 'Unsure' - a guess adds noise and weakens the result."),
    ("'Correct' means the statement is true for you in the stated period (it began or happened inside "
    "those dates). 'Not correct' means it is not."),
    ("Some statements are true of you and some are not. There is no pattern you are expected to find, "
    "and you cannot tell from the question which ones anything is 'predicting'."),
    "Do not look at any horoscope, chart or prediction about yourself before you finish.",
    "A few questions are deliberately asked twice. Please answer each one on its own merits.",
    "Do not change answers after finishing. Download your answers once, at the end.",
]

PREREGISTRATION = (
    "Primary analysis (fixed before any answer exists): across all matched pairs with two definite "
    "answers, count pairs where the chart-'high' window was Correct and its matched 'low' window was "
    "Not correct (favouring the chart) versus the reverse; one-sided exact sign test at alpha 0.05. "
    "Concordant pairs and any pair with an 'Unsure' answer are excluded. Secondary: the same test per "
    "category with Holm correction. Reported regardless of outcome: attrition by arm, repeat-question "
    "consistency, overall share answered Correct. Indicator set and window definitions are fixed; "
    "the sealed key hashes to the commitment shown below.")


class Item(BaseModel):
    model_config = ConfigDict(frozen=True)
    id: str
    category: str
    window_start: str
    window_end: str
    statement: str


class Questionnaire(BaseModel):
    """Public file: contains NOTHING that reveals which window is 'high' or 'low'."""

    model_config = ConfigDict(frozen=True)
    protocol_version: str
    questionnaire_id: str
    created_at: str
    indicator_set_version: str
    window_days: int
    items: list[Item]
    commitment: str
    instructions: list[str]
    preregistration: str


class PairKey(BaseModel):
    model_config = ConfigDict(frozen=True)
    category: str
    block: int
    high_item: str
    low_item: str
    high_score: float
    low_score: float


class Key(BaseModel):
    """Sealed: arm assignment and the data needed to reproduce the design."""

    model_config = ConfigDict(frozen=True)
    protocol_version: str
    questionnaire_id: str
    seed: int
    salt: str
    pairs: list[PairKey]
    repeats: dict[str, str]  # repeat item id -> original item id
    design: dict[str, dict[str, float]]


class Responses(BaseModel):
    model_config = ConfigDict(frozen=True)
    questionnaire_id: str
    answers: dict[str, Answer]
    completed_at: str | None = None


# ------------------------------------------------------------------ commitment / sealing
def commitment_of(key: Key) -> str:
    blob = json.dumps(key.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()


def verify_commitment(q: Questionnaire, key: Key) -> None:
    if commitment_of(key) != q.commitment:
        raise ValueError("key does not match the questionnaire's commitment: the design was altered "
                         "or the wrong key file was supplied")


def seal_key(key: Key) -> tuple[bytes, str]:
    """Return (encrypted key blob, reveal key). Store the reveal key somewhere you will not look."""
    reveal = Fernet.generate_key()
    return Fernet(reveal).encrypt(key.model_dump_json().encode()), reveal.decode()


def open_key(blob: bytes, reveal_key: str) -> Key:
    try:
        return Key.model_validate_json(Fernet(reveal_key.strip().encode()).decrypt(blob))
    except (InvalidToken, ValueError) as e:
        raise ValueError("cannot open the key: wrong reveal key or corrupted file") from e


# ------------------------------------------------------------------ generation
def _window_score(chart: Chart, category: str, start: date, end: date, samples: int) -> float:
    span = (end - start).days
    total = 0
    for k in range(samples):
        d = start + timedelta(days=round(k * span / (samples - 1)))
        total += I.score(I.indicators_on(chart, category, date_to_jd(d)))
    return total / samples


def generate(chart: Chart, today: date, categories: list[str], *, window_days: int = 120,
             block_windows: int = 4, min_gap: float = 1.0, n_repeats: int = 4, seed: int | None = None,
             start_age: int = 18, end_margin_days: int = 45, samples_per_window: int = 5,
             min_pairs_warn: int = 5, created_at: datetime | None = None
             ) -> tuple[Questionnaire, Key, list[str]]:
    if not categories or len(set(categories)) != len(categories):
        raise ValueError("give at least one category, without duplicates")
    for c in categories:
        if c not in STATEMENTS:
            raise ValueError(f"no questionnaire statement for '{c}'; available: {sorted(STATEMENTS)}")
    if block_windows < 2 or window_days < 30 or samples_per_window < 2:
        raise ValueError("block_windows >= 2, window_days >= 30, samples_per_window >= 2 required")
    birth = date.fromisoformat(chart.provenance.time.local_iso[:10])
    start = date(birth.year + start_age, birth.month, min(birth.day, 28))
    last = today - timedelta(days=end_margin_days)
    n_windows = ((last - start).days + 1) // window_days
    n_blocks = n_windows // block_windows
    if n_blocks < 2:
        raise ValueError("life span from age 18 to today is too short to form matched pairs")

    seed_used = seed if seed is not None else secrets.randbits(64)
    rng = random.Random(seed_used)
    windows = [(start + timedelta(days=i * window_days),
                start + timedelta(days=(i + 1) * window_days - 1)) for i in range(n_windows)]
    used: set[str] = set()

    def new_id() -> str:
        while True:
            x = "i" + format(rng.getrandbits(32), "08x")
            if x not in used:
                used.add(x)
                return x

    items: list[Item] = []
    pairs: list[PairKey] = []
    design: dict[str, dict[str, float]] = {}
    warnings: list[str] = []
    for cat in categories:
        scores = [_window_score(chart, cat, a, b, samples_per_window) for a, b in windows]
        jitter = [rng.random() for _ in windows]  # seeded tie-break; arms are otherwise chart-determined
        gaps: list[float] = []
        n_cat = 0
        for blk in range(n_blocks):
            idx = range(blk * block_windows, (blk + 1) * block_windows)
            hi = max(idx, key=lambda i: (scores[i], jitter[i]))
            lo = min(idx, key=lambda i: (scores[i], jitter[i]))
            gap = scores[hi] - scores[lo]
            if hi == lo or gap < min_gap:
                continue  # window scores too similar here: nothing to contrast, so nothing is asked
            made = []
            for w in (hi, lo):
                made.append(Item(id=new_id(), category=cat, window_start=windows[w][0].isoformat(),
                                 window_end=windows[w][1].isoformat(), statement=STATEMENTS[cat]))
            items += made
            pairs.append(PairKey(category=cat, block=blk, high_item=made[0].id, low_item=made[1].id,
                                 high_score=scores[hi], low_score=scores[lo]))
            gaps.append(gap)
            n_cat += 1
        design[cat] = {"n_windows": n_windows, "n_blocks": n_blocks, "n_pairs": n_cat,
                       "mean_score_gap": sum(gaps) / len(gaps) if gaps else 0.0}
        if n_cat < min_pairs_warn:
            warnings.append(f"category '{cat}' has only {n_cat} matched pair(s); it adds little power")
    if not pairs:
        raise ValueError("no matched pairs could be formed (indicator scores are too flat for this chart)")

    repeats: dict[str, str] = {}
    for original in rng.sample(items, min(n_repeats, len(items))):
        rid = new_id()
        items.append(original.model_copy(update={"id": rid}))
        repeats[rid] = original.id

    link = [(p.high_item, p.low_item) for p in pairs] + list(repeats.items())
    min_sep = min(5, max(1, len(items) // 4))
    for _ in range(500):
        rng.shuffle(items)
        pos = {it.id: n for n, it in enumerate(items)}
        if all(abs(pos[a] - pos[b]) >= min_sep for a, b in link):
            break
    else:
        warnings.append("could not keep paired/repeated items well separated in the question order")

    qid = "Q" + hashlib.sha256(f"{seed_used}|{[i.id for i in items]}".encode()).hexdigest()[:12]
    key = Key(protocol_version=PROTOCOL_VERSION, questionnaire_id=qid, seed=seed_used,
              salt=format(rng.getrandbits(128), "032x"), pairs=pairs, repeats=repeats, design=design)
    q = Questionnaire(
        protocol_version=PROTOCOL_VERSION, questionnaire_id=qid,
        created_at=(created_at or datetime.now(UTC)).astimezone(UTC).isoformat(),
        indicator_set_version=I.INDICATOR_SET_VERSION, window_days=window_days, items=items,
        commitment=commitment_of(key), instructions=INSTRUCTIONS, preregistration=PREREGISTRATION)
    return q, key, warnings


# ------------------------------------------------------------------ analysis
def sign_p(k: int, n: int) -> float:
    """One-sided exact sign test: P(X >= k), X ~ Binomial(n, 1/2). n = 0 -> 1.0."""
    return 1.0 if n == 0 else stats.binomial_sf(k, n, 0.5)


def critical_k(d: int, alpha: float = 0.05) -> int | None:
    """Smallest count (out of d discordant pairs) that reaches p <= alpha; None if impossible."""
    return next((k for k in range(d + 1) if sign_p(k, d) <= alpha), None)


def critical_table(ds=(5, 8, 10, 15, 20, 30, 40), alpha: float = 0.05) -> list[tuple[int, int | None, float | None]]:
    out = []
    for d in ds:
        k = critical_k(d, alpha)
        out.append((d, k, None if k is None else k / d))
    return out


class CategoryResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    category: str
    pairs_asked: int
    pairs_usable: int
    favour_chart: int
    against_chart: int
    both_correct: int
    both_not_correct: int
    p_one_sided: float
    significant_after_holm: bool


class PrimaryResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    favour_chart: int
    against_chart: int
    discordant: int
    p_one_sided: float
    p_two_sided: float
    critical_favour_count: int | None
    significant: bool


class AnalysisReport(BaseModel):
    model_config = ConfigDict(frozen=True)
    n_questionnaires: int
    pairs_asked: int
    pairs_usable: int
    share_correct_overall: float | None
    unsure_rate_high_windows: float | None
    unsure_rate_low_windows: float | None
    repeat_consistency: float | None
    n_repeat_pairs_compared: int
    categories: list[CategoryResult]
    primary: PrimaryResult
    flags: list[str]
    verdict: str
    caveats: list[str]


def analyse(sets: list[tuple[Questionnaire, Key, Responses]], alpha: float = 0.05) -> AnalysisReport:
    if not sets:
        raise ValueError("nothing to analyse")
    cat: dict[str, dict[str, int]] = defaultdict(
        lambda: {"asked": 0, "usable": 0, "b": 0, "c": 0, "yy": 0, "nn": 0})
    hi_n = hi_u = lo_n = lo_u = definite = correct = rep_n = rep_agree = 0
    for q, key, resp in sets:
        verify_commitment(q, key)
        if not (key.questionnaire_id == q.questionnaire_id == resp.questionnaire_id):
            raise ValueError("questionnaire id mismatch between questionnaire, key and responses")
        unknown = set(resp.answers) - {i.id for i in q.items}
        if unknown:
            raise ValueError(f"responses contain item ids not in the questionnaire: {sorted(unknown)[:3]}")
        a = resp.answers
        for v in a.values():
            if v != "unsure":
                definite += 1
                correct += v == "correct"
        for p in key.pairs:
            h, lo = a.get(p.high_item, "unsure"), a.get(p.low_item, "unsure")
            c = cat[p.category]
            c["asked"] += 1
            hi_n += 1
            lo_n += 1
            hi_u += h == "unsure"
            lo_u += lo == "unsure"
            if h == "unsure" or lo == "unsure":
                continue
            c["usable"] += 1
            if h == "correct" and lo == "not_correct":
                c["b"] += 1
            elif h == "not_correct" and lo == "correct":
                c["c"] += 1
            elif h == "correct":
                c["yy"] += 1
            else:
                c["nn"] += 1
        for rid, oid in key.repeats.items():
            x, y = a.get(rid, "unsure"), a.get(oid, "unsure")
            if x != "unsure" and y != "unsure":
                rep_n += 1
                rep_agree += x == y

    names = sorted(cat)
    pvals = [sign_p(cat[n]["b"], cat[n]["b"] + cat[n]["c"]) for n in names]
    holm = stats.holm_bonferroni(pvals, alpha)
    results = [CategoryResult(
        category=n, pairs_asked=cat[n]["asked"], pairs_usable=cat[n]["usable"], favour_chart=cat[n]["b"],
        against_chart=cat[n]["c"], both_correct=cat[n]["yy"], both_not_correct=cat[n]["nn"],
        p_one_sided=p, significant_after_holm=h) for n, p, h in zip(names, pvals, holm, strict=True)]

    B = sum(cat[n]["b"] for n in names)
    C = sum(cat[n]["c"] for n in names)
    D = B + C
    p1 = sign_p(B, D)
    p2 = 1.0 if D == 0 else min(1.0, 2 * min(sign_p(B, D), sign_p(C, D)))
    primary = PrimaryResult(favour_chart=B, against_chart=C, discordant=D, p_one_sided=p1,
                            p_two_sided=p2, critical_favour_count=critical_k(D, alpha),
                            significant=D > 0 and p1 <= alpha)
    asked = sum(cat[n]["asked"] for n in names)
    usable = sum(cat[n]["usable"] for n in names)
    consistency = rep_agree / rep_n if rep_n else None
    u_hi = hi_u / hi_n if hi_n else None
    u_lo = lo_u / lo_n if lo_n else None
    share = correct / definite if definite else None

    flags: list[str] = []
    if consistency is not None and rep_n >= 3 and consistency < 0.8:
        flags.append(f"Repeat questions agreed only {consistency:.0%} of the time: recall is unreliable, "
                     "so results are weak evidence either way.")
    if u_hi is not None and u_lo is not None and abs(u_hi - u_lo) > 0.15:
        flags.append("'Unsure' answers differ by arm by more than 15 points: the usable pairs may be a "
                     "biased subset.")
    if asked and usable / asked < 0.6:
        flags.append("Fewer than 60% of pairs had two definite answers; power is much reduced.")
    if share is not None and (share > 0.9 or share < 0.05):
        flags.append(f"{share:.0%} of definite answers were 'Correct': the statements barely discriminate "
                     "between windows, so no chart-based contrast is possible.")
    if D < 5:
        verdict = (f"No conclusion possible: only {D} discordant pair(s). Even if every one favoured the "
                   "chart, the one-sided exact test cannot reach p<=0.05 with fewer than 5. Add more "
                   "people or categories.")
    elif primary.significant:
        verdict = (f"The pre-registered primary test is significant ({B} of {D} discordant pairs favour "
                   f"the chart; one-sided p={p1:.4f}). In these answers, windows the fixed indicator set "
                   "scored high had more reported incidents than matched low windows. That is an "
                   "association in self-reported data from a small number of people; it needs independent "
                   "replication, and it does not show that planets cause events.")
    else:
        verdict = (f"The pre-registered primary test is not significant ({B} of {D} discordant pairs "
                   f"favour the chart; one-sided p={p1:.4f}). There is no evidence here that the "
                   "indicator set separates windows with more incidents from matched windows with "
                   "fewer. With this few pairs only large effects are detectable, so this does not "
                   "prove there is none.")
    return AnalysisReport(
        n_questionnaires=len(sets), pairs_asked=asked, pairs_usable=usable, share_correct_overall=share,
        unsure_rate_high_windows=u_hi, unsure_rate_low_windows=u_lo, repeat_consistency=consistency,
        n_repeat_pairs_compared=rep_n, categories=results, primary=primary, flags=flags, verdict=verdict,
        caveats=[
            "Self-reported recall of dates and events is imperfect; documents are better than memory.",
            ("The indicator set is a fixed convention (UNVERIFIED_CONVENTION), not a classical rule set; "
            "a null result says nothing about other rule definitions."),
            "Categories within one person reuse the same windows, so category tests are not independent.",
            ("Pairs from one person share that person's recall habits; pooling people is more informative "
            "than adding items for the same person."),
        ])
