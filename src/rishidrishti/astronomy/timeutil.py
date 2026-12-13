"""Civil time -> UTC -> Julian dates, with explicit warnings about timezone ambiguity.

Historical civil time is the weakest link in a birth chart: IANA tzdata encodes historical
offsets (e.g. Asia/Kolkata was +05:21:10 MMT before 1906, +06:30 in 1942-45), but its
accuracy for dates before ~1970 varies by region. We surface that instead of hiding it.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

from skyfield.api import load

from .models import TimeInput


@lru_cache(maxsize=1)
def timescale():
    # builtin=True: uses Skyfield's bundled delta-T / leap-second tables (no network).
    return load.timescale(builtin=True)


def _wall_time_exists(naive: datetime, tz: ZoneInfo) -> bool:
    """False when the wall time falls in a DST spring-forward gap."""
    aware = naive.replace(tzinfo=tz)
    roundtrip = aware.astimezone(UTC).astimezone(tz).replace(tzinfo=None)
    return roundtrip == naive


def to_time_input(
    local: datetime,
    tz_name: str | None = None,
    utc_offset_hours: float | None = None,
) -> TimeInput:
    """Convert a naive local datetime to a `TimeInput`.

    Exactly one of `tz_name` (IANA zone, history-aware) or `utc_offset_hours` (fixed offset)
    must be given. `local` must be naive (no tzinfo) so there is no hidden conversion.
    """
    if local.tzinfo is not None:
        raise ValueError("pass a naive local datetime; give the zone via tz_name/utc_offset_hours")
    if (tz_name is None) == (utc_offset_hours is None):
        raise ValueError("give exactly one of tz_name or utc_offset_hours")

    warnings: list[str] = []
    if tz_name is not None:
        tz = ZoneInfo(tz_name)
        if not _wall_time_exists(local, tz):
            raise ValueError(f"{local} does not exist in {tz_name} (DST gap); correct the input")
        fold0 = local.replace(tzinfo=tz, fold=0).utcoffset()
        fold1 = local.replace(tzinfo=tz, fold=1).utcoffset()
        if fold0 != fold1:
            warnings.append(
                "Ambiguous local time (DST fold): earlier occurrence (fold=0) was used; "
                f"alternatives differ by {(fold0 - fold1).total_seconds() / 3600:+.2f} h."
            )
        offset = fold0
        if local.year < 1970:
            warnings.append(
                "Pre-1970 civil time: historical timezone data may be incomplete; "
                "verify the offset against a primary record."
            )
    else:
        offset = timedelta(hours=utc_offset_hours)

    utc = (local - offset).replace(tzinfo=UTC)
    ts = timescale()
    t = ts.from_datetime(utc)
    return TimeInput(
        local_iso=local.isoformat(),
        tz_name=tz_name,
        utc_offset_hours=offset.total_seconds() / 3600,
        utc_iso=utc.isoformat(),
        jd_ut=float(t.ut1),
        jd_tt=float(t.tt),
        delta_t_seconds=float(t.delta_t),
        warnings=warnings,
    )


def time_from_jd_ut(jd_ut: float):
    """Skyfield Time from a UT1 Julian date."""
    return timescale().ut1_jd(jd_ut)
