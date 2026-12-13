# Known limitations (Phase 1)

1. **Ayanamsha**: only Lahiri is implemented. Raman, Krishnamurti, Fagan-Bradley use Newcomb precession plus extra corrections in Swiss Ephemeris; they are refused, not approximated. Lahiri was verified against the Swiss Ephemeris *source* and internal consistency checks (value at t0, ~23d51' at J2000, precession rate) - **not** against Swiss Ephemeris *output*, because the `pyswisseph` binary is blocked by this machine's Application Control policy.
2. **True node**: the instantaneous osculating node of the Moon's geocentric orbit (DE440s state, geometric, in the true ecliptic of date). It is checked against NASA Horizons (13 epochs, 1850-2132, `tests/test_true_node_vs_horizons.py`): the J2000-frame node matches Horizons' `OM` to under 0.1 arcsec, and the of-date value matches an independent rotation of Horizons' OM and inclination to under 1 arcsec. **That validates the geometry, not any published convention.** Software differs on what a "true node" is (instantaneous osculating vs smoothed), so values can differ from Swiss Ephemeris or printed tables by up to ~1.5 deg; no Swiss Ephemeris comparison exists. The **mean node remains the default**. *Bug fixed:* an earlier version applied precession and nutation twice and was wrong by up to ~2 deg at the ends of the kernel span (about 0.14 deg in 1990); charts built with `node_type="true"` before this fix were wrong by that amount.
3. **Planet bodies** use system barycenters for Mercury-Saturn (negligible offset).
4. **Ephemeris range**: DE440s covers 1849-2150 only.
5. **Sunrise**: -0.8333 deg threshold at the given latitude, sea-level, no elevation or local refraction. Horizons' refraction threshold differs, giving ~2 min spread (documented in tests).
6. **Vedic vara** uses local *mean* solar date derived from longitude, which can be wrong near the date line or unusual civil time zones.
7. **Houses**: whole-sign only. No Placidus/Sripati/Bhava Chalit yet.
8. **Historical civil time**: tzdata before ~1970 may be wrong for a given place; we warn but cannot fix. Birth-time rectification is not implemented.
9. **Tests use 6 epochs x 7 bodies** (1950-2024) against Horizons, max error 0.13". This is not a global guarantee, e.g. nothing yet covers 1850-1950 or 2030-2150.
10. Skyfield emits a NumPy 2.5 DeprecationWarning (upstream).
11. **No astrological claim is made or validated in Phase 1.** There is no evidence in this project that astrological interpretation predicts events; Phase 5 is designed to test that, and to report a null result honestly.
