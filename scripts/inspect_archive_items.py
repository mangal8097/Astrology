"""Print archive.org metadata for candidate source texts (read-only; downloads nothing).
Usage: python scripts/inspect_archive_items.py id1 id2 ...
"""
import json
import sys
import urllib.request

for ident in sys.argv[1:]:
    try:
        with urllib.request.urlopen(f"https://archive.org/metadata/{ident}", timeout=40) as r:
            d = json.load(r)
    except Exception as e:  # noqa: BLE001 - report and continue
        print(f"\n## {ident}\n  ERROR: {e}")
        continue
    m = d.get("metadata", {})
    files = d.get("files", [])
    txt = [f for f in files if f["name"].lower().endswith(("_djvu.txt", ".txt"))]
    pdf = [f for f in files if f["name"].lower().endswith(".pdf")]
    print(f"\n## {ident}")
    print("  title    :", str(m.get("title"))[:110])
    print("  creator  :", m.get("creator"), "| date:", m.get("date") or m.get("year"), "| language:", m.get("language"))
    print("  publisher:", m.get("publisher"))
    print("  licence  :", m.get("licenseurl"), "| rights:", str(m.get("rights"))[:100])
    print("  access   :", m.get("access-restricted-item"), "| collection:", m.get("collection"))
    print("  txt files:", [(f["name"][:60], f.get("size")) for f in txt][:3])
    print("  pdf files:", [(f["name"][:60], f.get("size")) for f in pdf][:2])
    print("  desc     :", str(m.get("description"))[:200].replace("\n", " "))
