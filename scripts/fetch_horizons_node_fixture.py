"""Fetch the Moon's osculating ascending-node longitude from NASA/JPL Horizons (regression fixture).

Writes tests/fixtures/horizons_moon_node.json. Horizons ELEMENTS output for the Moon, geocentric
(500@399), geometric, ecliptic of J2000 / ICRF reference frame; the field 'OM' is the longitude of
the ascending node. Epochs are given and returned in TDB (JD).

Run manually (needs network):  python scripts/fetch_horizons_node_fixture.py
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

URL = "https://ssd.jpl.nasa.gov/api/horizons.api"
# JD (TDB), spread over the DE440s span and over the ~18.6-year node cycle and the Moon's 27-day
# orbit. Sorted, because Horizons returns rows chronologically whatever the request order.
EPOCHS = [2397000.5, 2415020.5, 2433282.5, 2442639.77, 2448057.77, 2451545.0, 2451920.3,
          2455506.25, 2457000.1, 2460389.63, 2462500.9, 2469000.5, 2500000.5]
assert EPOCHS == sorted(EPOCHS)


def main() -> None:
    params = {
        "format": "text", "COMMAND": "'301'", "OBJ_DATA": "'NO'", "MAKE_EPHEM": "'YES'",
        "EPHEM_TYPE": "'ELEMENTS'", "CENTER": "'500@399'", "TLIST_TYPE": "'JD'",
        "TLIST": "'" + " ".join(repr(v) for v in EPOCHS) + "'",
        "REF_PLANE": "'ECLIPTIC'", "REF_SYSTEM": "'ICRF'", "OUT_UNITS": "'AU-D'", "CSV_FORMAT": "'NO'",
    }
    with urllib.request.urlopen(URL + "?" + urllib.parse.urlencode(params), timeout=90) as r:
        text = r.read().decode()
    block = text.split("$$SOE")[1].split("$$EOE")[0]
    jds = [float(x) for x in re.findall(r"^\s*(\d+\.\d+) = A\.D\.", block, flags=re.MULTILINE)]
    oms = [float(x) for x in re.findall(r"OM=\s*(-?\d+\.\d+E[+-]\d+)", block)]
    ins = [float(x) for x in re.findall(r"IN=\s*(-?\d+\.\d+E[+-]\d+)", block)]
    if len(jds) != len(EPOCHS) or len(oms) != len(EPOCHS) or len(ins) != len(EPOCHS):
        raise RuntimeError(f"expected {len(EPOCHS)} rows, got {len(jds)} epochs / {len(oms)} OM values")
    for want, got in zip(EPOCHS, jds, strict=True):  # row/label alignment check, as in the other fixture
        if abs(want - got) > 1e-6:
            raise RuntimeError(f"epoch misalignment: asked {want}, got {got}")
    out = {
        "source": "NASA/JPL Horizons API, EPHEM_TYPE=ELEMENTS, body 301 (Moon), centre 500@399",
        "quantity": "OM, IN: ascending-node longitude and inclination, geometric osculating, ecliptic of J2000 (ICRF)",
        "time_scale": "TDB",
        "rows": [{"jd_tdb": jd, "om_deg": om, "in_deg": i}
                 for jd, om, i in zip(jds, oms, ins, strict=True)],
    }
    path = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "horizons_moon_node.json"
    path.write_text(json.dumps(out, indent=2) + "\n")
    print("wrote", path, "\n", out["rows"][:2])


if __name__ == "__main__":
    main()
