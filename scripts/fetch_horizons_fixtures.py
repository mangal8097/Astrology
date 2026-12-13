"""Fetch independent reference positions from NASA/JPL Horizons for regression tests.

Writes tests/fixtures/horizons_reference.json. Reference quantity: Horizons
quantity 31 (observer ecliptic longitude/latitude, IAU76/80 ecliptic of date,
apparent: light-time, deflection and stellar aberration included), geocentric
center 500@399, UT time scale.

Run manually (needs network):  python -I scripts/fetch_horizons_fixtures.py
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

BODIES = {
    "sun": "10",
    "moon": "301",
    "mercury": "199",
    "venus": "299",
    "mars": "499",
    "jupiter": "599",
    "saturn": "699",
}
# (label, JD in UT). Spread across eras; all inside DE440s coverage (1849-2150).
# Horizons returns TLIST rows in chronological order regardless of request order,
# so EPOCHS MUST be sorted by JD (enforced below).
EPOCHS = {
    "1950-01-01 00:00": 2433282.5,
    "1975-08-15 06:30": 2442639.770833333,
    "1990-06-15 06:30": 2448057.770833333,
    "J2000.0": 2451545.0,
    "2010-11-05 18:00": 2455506.25,
    "2024-03-20 03:06": 2460389.629166667,
}
assert list(EPOCHS.values()) == sorted(EPOCHS.values()), "EPOCHS must be sorted by JD"
URL = "https://ssd.jpl.nasa.gov/api/horizons.api"


def fetch(command: str) -> list[tuple[float, float]]:
    params = {
        "format": "text",
        "COMMAND": f"'{command}'",
        "OBJ_DATA": "'NO'",
        "MAKE_EPHEM": "'YES'",
        "EPHEM_TYPE": "'OBSERVER'",
        "CENTER": "'500@399'",
        "TLIST_TYPE": "'JD'",
        "TIME_TYPE": "'UT'",
        "TLIST": "'" + " ".join(repr(v) for v in EPOCHS.values()) + "'",
        "QUANTITIES": "'31'",
        "ANG_FORMAT": "'DEG'",
        "CSV_FORMAT": "'NO'",
    }
    with urllib.request.urlopen(URL + "?" + urllib.parse.urlencode(params), timeout=60) as r:
        text = r.read().decode()
    block = text.split("$$SOE")[1].split("$$EOE")[0]
    rows = []
    for line in block.strip().splitlines():
        nums = re.findall(r"-?\d+\.\d+", line)
        rows.append((float(nums[-2]), float(nums[-1])))
    if len(rows) != len(EPOCHS):
        raise RuntimeError(f"{command}: expected {len(EPOCHS)} rows, got {len(rows)}")
    return rows


def main() -> None:
    out = {
        "source": "NASA/JPL Horizons API v1.2 (target ephemeris DE441)",
        "quantity": "31 ObsEcLon/ObsEcLat, IAU76/80 ecliptic of date, apparent, geocentric",
        "time_scale": "UT (UTC after 1972, UT1 before)",
        "epochs_jd_ut": EPOCHS,
        "positions": {},
    }
    for name, cmd in BODIES.items():
        rows = fetch(cmd)
        if name == "sun":
            # Independent sanity check on row/label alignment: the Sun at J2000.0
            # (2000-01-01 12:00 UT) has apparent ecliptic-of-date longitude ~280.37 deg.
            j2000_row = rows[list(EPOCHS).index("J2000.0")]
            assert abs(j2000_row[0] - 280.37) < 0.02, f"row/label misalignment: {j2000_row}"
        out["positions"][name] = {
            label: {"lon": lon, "lat": lat} for label, (lon, lat) in zip(EPOCHS, rows)
        }
        print(name, rows[0])
    path = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "horizons_reference.json"
    path.write_text(json.dumps(out, indent=2))
    print("wrote", path)


if __name__ == "__main__":
    main()
