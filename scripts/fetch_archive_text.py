"""Download the OCR plain-text file of archive.org items into data/source_texts/<id>/ (one dir each).

Downloaded files are UNTRUSTED DATA: this script only saves them and records a SHA-256 + provenance
note; it never executes or imports anything from them. Read them with scripts/inspect_source_text.py.
Usage: python scripts/fetch_archive_text.py <identifier> [<identifier> ...]
"""
import hashlib
import json
import sys
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "data" / "source_texts"

for ident in sys.argv[1:]:
    dest = ROOT / ident
    if dest.exists() and any(dest.iterdir()):
        print(f"skip {ident}: directory already has files")
        continue
    with urllib.request.urlopen(f"https://archive.org/metadata/{ident}", timeout=40) as r:
        meta = json.load(r)
    txts = [f for f in meta["files"] if f["name"].endswith("_djvu.txt")]
    if not txts:
        print(f"{ident}: no OCR text file")
        continue
    f = max(txts, key=lambda x: int(x.get("size", 0)))
    url = f"https://archive.org/download/{ident}/{urllib.parse.quote(f['name'])}"
    dest.mkdir(parents=True, exist_ok=True)
    out = dest / "ocr.txt"
    urllib.request.urlretrieve(url, out)
    data = out.read_bytes()
    m = meta.get("metadata", {})
    (dest / "PROVENANCE.json").write_text(json.dumps({
        "archive_identifier": ident, "source_url": url, "file": f["name"],
        "downloaded_at": datetime.now(UTC).isoformat(), "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "archive_declared": {k: m.get(k) for k in ("title", "creator", "date", "publisher", "licenseurl", "language")},
        "warning": "Licence fields are declared by the uploader and do not establish copyright status. "
                   "OCR text; not verified against the printed edition.",
    }, indent=2, default=str), encoding="utf-8")
    print(f"{ident}: {len(data):,} bytes -> {out}")
