"""Print the opening lines and simple structure counts of a downloaded OCR text (read-only).
Usage: python scripts/inspect_source_text.py <identifier> [n_lines]
"""
import re
import sys
from pathlib import Path

ident = sys.argv[1]
n = int(sys.argv[2]) if len(sys.argv) > 2 else 40
p = Path(__file__).resolve().parents[1] / "data" / "source_texts" / ident / "ocr.txt"
text = p.read_text(encoding="utf-8", errors="replace")
lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
print(f"## {ident}: {len(text):,} chars, {len(lines):,} non-empty lines")
print("--- first lines:")
for ln in lines[:n]:
    print("  ", ln[:140])
chap = re.findall(r"(?im)^\s*(?:chapter|adhy[aā]ya|ch\.)\s+([ivxlc\d]+)\b", text)
print("--- 'Chapter N' headings found:", len(chap), chap[:12])
for term in ("Jaimini", "Parasara", "Parashara", "Mimamsa", "Mīmāṃsā", "Karaka", "Atmakaraka", "Yoga", "Dasa", "Dasha", "navamsa", "Vimsottari"):
    print(f"   {term:12} {len(re.findall(term, text, flags=re.IGNORECASE))}")
