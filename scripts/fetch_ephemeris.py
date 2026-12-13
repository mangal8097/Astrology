"""Download the JPL DE440s kernel into data/ephemeris/ and verify its SHA-256.

The checksum below was recorded when this project first downloaded the file. If NASA ever republishes
the kernel the check will fail loudly - investigate rather than overriding it.
Usage: python scripts/fetch_ephemeris.py
"""
import hashlib
import sys
import urllib.request
from pathlib import Path

URL = "https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/de440s.bsp"
SHA256 = "C1C7FEEAB882263FC493A9D5A5B2DDD71B54826CDF65D8D17A76126B260A49F2"
dst = Path(__file__).resolve().parents[1] / "data" / "ephemeris" / "de440s.bsp"


def digest(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


dst.parent.mkdir(parents=True, exist_ok=True)
if not dst.exists():
    print("downloading", URL)
    urllib.request.urlretrieve(URL, dst)
d = digest(dst)
if d != SHA256:
    print(f"CHECKSUM MISMATCH\n  expected {SHA256}\n  got      {d}", file=sys.stderr)
    sys.exit(1)
print("ok:", dst, d)
