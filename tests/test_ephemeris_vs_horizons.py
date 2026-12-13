"""Phase 1 accuracy gate: our apparent ecliptic longitudes vs independent NASA/JPL Horizons."""
import json
from pathlib import Path

import pytest

from rishidrishti.astronomy.ephemeris import CLASSICAL_BODIES, compute_body, signed_diff
from rishidrishti.astronomy.timeutil import timescale

REF = json.loads((Path(__file__).parent / "fixtures" / "horizons_reference.json").read_text())
CASES = [(b, lab) for b in CLASSICAL_BODIES for lab in REF["epochs_jd_ut"]]
TOLERANCE_ARCSEC = 0.5  # measured agreement is ~0.1"; leave headroom for platform float noise


def test_fixture_epochs_are_chronological_and_aligned():
    jds = list(REF["epochs_jd_ut"].values())
    assert jds == sorted(jds)
    # Sun at J2000.0 must be ~280.37 deg: guards against label/row misalignment in fixtures.
    assert REF["positions"]["sun"]["J2000.0"]["lon"] == pytest.approx(280.369, abs=0.01)


UTC_START_JD = 2441317.5  # 1972-01-01: Horizons "UT" tags are UTC from here, UT1 before


def horizons_epoch_to_ut1_jd(jd_tag: float) -> float:
    """Horizons labels both UT1 (pre-1972) and UTC (post-1972) as 'UT'. Convert to the UT1 JD
    that compute_body expects (UT1-UTC reaches ~0.36 s, i.e. ~0.2 arcsec for the Moon)."""
    if jd_tag < UTC_START_JD:
        return jd_tag
    ts = timescale()
    y, mo, d, h, mi, s = ts.ut1_jd(jd_tag).ut1_calendar()  # pure JD->calendar, no scale change
    return float(ts.utc(int(y), int(mo), int(d), int(h), int(mi), float(s)).ut1)


@pytest.mark.parametrize("body,label", CASES)
def test_tropical_longitude_matches_horizons(body, label):
    jd = horizons_epoch_to_ut1_jd(REF["epochs_jd_ut"][label])
    got = compute_body(body, jd, ayanamsha_key=None).tropical_lon
    want = REF["positions"][body][label]["lon"]
    assert abs(signed_diff(got, want)) * 3600 < TOLERANCE_ARCSEC
