# Phase 4: event analysis and forecasting

## Implemented and tested
- `analysis/transits.py`: transit positions, sign ingresses (bisected to ~1 min), stations, natal
  contacts, sade-sati flag. Checked against five well-known ingress dates and two Saturn stations.
- `analysis/events.py`: `LifeEvent`, `ForecastClaim`, and `RecordLog`, an append-only SHA-256
  hash-chained log. Tamper, deletion and out-of-order clocks are detected. Forecast records are
  refused if their window is not strictly after the log's own date (no back-dating), if they lack
  claims or observable criteria, or if they concern death / serious illness / accidents / divorce /
  pregnancy / financial ruin. The forbidden-term gate is at the log, so it cannot be bypassed by
  calling the log directly.
- `analysis/indicators.py`: a FIXED, versioned indicator set per event category (v1.0). Fixed so it
  cannot be tuned after seeing events. Unweighted (no invented weights).
- `analysis/retrospective.py`: scores each event, compares with control dates, reports each
  indicator's base rate, and labels output `RETROSPECTIVE`.
- `forecast/engine.py`: forecasts for 30d / 90d / 6m / 12m / 3y / 5y, conditional wording,
  qualitative confidence only, alternatives, assumptions, limitations, observable criteria and
  follow-up date; `register_forecast` writes it to the log.

## What the demo run showed (and what it means)
On a synthetic chart, `md_lord_relevant` was true on 100% of ordinary dates for two categories
because the control span sat inside one long Saturn mahadasha and Saturn is a listed significator.
An always-true indicator adds a point to every score without carrying information. The analysis now
flags any indicator with base rate >= 90% or <= 2% as unable to discriminate. A second indicator
that double-counted two others was removed. This is exactly why base rates and controls are
reported: raw "the dasha lord matched" statements would have looked supportive of almost anything.

## Honest limits
- **No evidence these indicators predict anything.** The category -> house/significator mapping is a
  convention (`UNVERIFIED_CONVENTION`), not traced to a verified text. Nothing here is validated.
- **Confidence labels are not probabilities.** They compare a window to the person's own baseline.
- **Control dates are autocorrelated.** Dashas last years; the effective sample is far smaller than
  its nominal size, so percentile figures are unstable. Proper inference is Phase 5.
- **A local hash chain proves consistency, not honesty.** The machine owner could rebuild the whole
  chain. For genuine preregistration, publish the head hash externally at the time of writing.
- **Event dates and categories are self-reported**; the analyzer cannot detect recall errors, and
  deciding what counts as "a career event" is itself subjective.
- **Transits** use the mean node, whole-sign houses and Lahiri only. Aspects, divisional-chart
  transits, ashtakavarga and Jaimini techniques are PLANNED, not implemented.
- The rule engine (Phase 3) is **not yet wired into forecasts**; forecasts use only the fixed
  indicators. Connecting them is a planned step, and would need base-rate checks for every rule.
- Forecasts sample weekly (configurable), so a brief ingress between samples can be missed.
- The forecast engine refuses forbidden topics by keyword; keyword filters are not a guarantee that
  no sensitive claim can be expressed in other words.
