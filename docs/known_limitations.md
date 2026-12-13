# Known limitations (Phase 1)

1. **Ayanamsha**: only Lahiri is implemented. Raman, Krishnamurti, Fagan-Bradley use Newcomb precession plus extra corrections in Swiss Ephemeris; they are refused, not approximated. Lahiri was verified against the Swiss Ephemeris *source* and internal consistency checks (value at t0, ~23d51' at J2000, precession rate) - **not** against Swiss Ephemeris *output*, because the `pyswisseph` binary is blocked by this machine's Application Control policy.
2. **True node**: computed from the osculating orbit on the J2000 ecliptic then rotated by general precession + nutation. It has **no external reference test** yet (only a <2 deg sanity bound vs the mean node). Prefer the mean node until validated against Horizons/SE.
3. **Planet bodies** use system barycenters for Mercury-Saturn (negligible offset).
4. **Ephemeris range**: DE440s covers 1849-2150 only.
5. **Sunrise**: -0.8333 deg threshold at the given latitude, sea-level, no elevation or local refraction. Horizons' refraction threshold differs, giving ~2 min spread (documented in tests).
6. **Vedic vara** uses local *mean* solar date derived from longitude, which can be wrong near the date line or unusual civil time zones.
7. **Houses**: whole-sign only. No Placidus/Sripati/Bhava Chalit yet.
8. **Historical civil time**: tzdata before ~1970 may be wrong for a given place; we warn but cannot fix. Birth-time rectification is not implemented.
9. **Tests use 6 epochs x 7 bodies** (1950-2024) against Horizons, max error 0.13". This is not a global guarantee, e.g. nothing yet covers 1850-1950 or 2030-2150.
10. Skyfield emits a NumPy 2.5 DeprecationWarning (upstream).
11. **No astrological claim is made or validated in Phase 1.** There is no evidence in this project that astrological interpretation predicts events; Phase 5 is designed to test that, and to report a null result honestly.
