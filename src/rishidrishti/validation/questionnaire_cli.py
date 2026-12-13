"""Command-line workflow for the incident questionnaire.

    python -m rishidrishti.validation.questionnaire_cli make   --birth 1990-06-15T12:00 --lat 28.6139 --lon 77.2090 \
           --tz Asia/Kolkata --categories employment_change travel relocation --out outdir
    python -m rishidrishti.validation.questionnaire_cli analyse --sets outdir_A outdir_B --reveal KEY1 KEY2

`make` writes into --out:
    questionnaire.html     give THIS to the respondent (offline form; downloads responses.json)
    questionnaire.json     the public questionnaire (what the form embeds)
    key.sealed             encrypted arm assignment - do not open before answers are collected
    reveal.key.txt         the key that opens key.sealed - keep it separate (e.g. with a third party)
    COMMITMENT.txt         SHA-256 of the design: publish/email it BEFORE giving out the form
`analyse` needs each directory to contain questionnaire.json, key.sealed and responses.json.
No birth details are written to any of these files.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

from ..chart.builder import build_chart
from . import questionnaire as Q
from .questionnaire_html import render_html


def cmd_make(a: argparse.Namespace) -> int:
    out = Path(a.out)
    if out.exists() and any(out.iterdir()):
        print(f"refusing to write into non-empty directory {out}", file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    chart = build_chart(datetime.fromisoformat(a.birth), a.lat, a.lon, tz_name=a.tz)
    q, key, warns = Q.generate(chart, date.fromisoformat(a.today) if a.today else date.today(),
                               a.categories, window_days=a.window_days)
    blob, reveal = Q.seal_key(key)
    (out / "questionnaire.json").write_text(q.model_dump_json(indent=2), encoding="utf-8")
    (out / "questionnaire.html").write_text(render_html(q), encoding="utf-8")
    (out / "key.sealed").write_bytes(blob)
    (out / "reveal.key.txt").write_text(reveal + "\n", encoding="utf-8")
    (out / "COMMITMENT.txt").write_text(q.commitment + "\n", encoding="utf-8")
    d_pairs = len(key.pairs)
    print(f"questionnaire {q.questionnaire_id}: {len(q.items)} questions ({d_pairs} matched pairs, "
          f"{len(key.repeats)} repeats)")
    for w in warns:
        print("  warning:", w)
    print(f"commitment {q.commitment}")
    print("Next: record the commitment somewhere timestamped, move reveal.key.txt away, "
          "give questionnaire.html to the respondent.")
    print("Power note (one-sided exact sign test, alpha 0.05): discordant pairs needed to reach p<=0.05")
    for dpairs, k, share in Q.critical_table():
        print(f"  {dpairs:>2} discordant pairs: need >= {k} favouring the chart ({share:.0%})")
    return 0


def cmd_analyse(a: argparse.Namespace) -> int:
    if len(a.sets) != len(a.reveal):
        print("give one --reveal key per directory in --sets", file=sys.stderr)
        return 2
    sets = []
    for d, rk in zip(a.sets, a.reveal, strict=True):
        p = Path(d)
        q = Q.Questionnaire.model_validate_json((p / "questionnaire.json").read_text(encoding="utf-8"))
        key = Q.open_key((p / "key.sealed").read_bytes(), rk)
        resp = Q.Responses.model_validate(json.loads((p / "responses.json").read_text(encoding="utf-8")))
        sets.append((q, key, resp))
    r = Q.analyse(sets)
    print(json.dumps(r.model_dump(mode="json"), indent=2))
    print("\nVERDICT:", r.verdict)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("--birth", required=True, help="local birth datetime, e.g. 1990-06-15T12:00")
    m.add_argument("--lat", type=float, required=True)
    m.add_argument("--lon", type=float, required=True)
    m.add_argument("--tz", required=True, help="IANA zone, e.g. Asia/Kolkata")
    m.add_argument("--categories", nargs="+", required=True, choices=sorted(Q.STATEMENTS))
    m.add_argument("--window-days", type=int, default=120)
    m.add_argument("--today", help="override today's date (YYYY-MM-DD)")
    m.add_argument("--out", required=True)
    m.set_defaults(fn=cmd_make)
    n = sub.add_parser("analyse")
    n.add_argument("--sets", nargs="+", required=True)
    n.add_argument("--reveal", nargs="+", required=True)
    n.set_defaults(fn=cmd_analyse)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
