# ADR-056 — Failure causal outcome measurement

## Status

**APPROVED FOR OFFLINE MEASUREMENT — 2026-08-15.** No execution authority and
no parameter promotion.

## Decision

- Retest close remains the ADR-054/055 structural-room eligibility observation.
- A simulated trade cannot enter before confirmation; outcome entry is the
  first valid closed-5m failed-reclaim trigger close.
- The geometry family's frozen invalidation price owns the simulated stop.
- Target sensitivity is 0.25/0.50/0.75/1.00 initial R.
- Outcome horizons are 12/24/48/96 closed-5m bars (1/2/4/8 hours).
- Starting strictly after the trigger bar, the first closed bar whose high/low
  touches target or stop owns the outcome.
- If target and stop are both touched in the same 5m bar, the outcome is
  `AMBIGUOUS_SAME_BAR`; it is never counted as a win.
- MFE and MAE are measured causally inside each fixed horizon in initial-R units.
- LONG/SHORT, geometry, latch policy and parameter cohorts remain separate.

## Research boundary

The grid measures sensitivity and attrition only. It does not select a target,
apply historical fees/funding, infer intrabar order, produce TradeIntent, or
change ADR-054 canonical ownership. Walk-forward/OOS selection is later and
requires effective-dated PIT metadata.

## Acceptance

- Strictly later closed bars only; no trigger-bar fill/exit look-ahead.
- Directional mirror and same-bar ambiguity tests.
- Trigger-close entry and frozen invalidation provenance.
- No automatic best selection and candidate execution false.

## V15 reference-cohort result

The 96-day causal replay completed over the same 91,357 unique anchors. For
noncanonical local-risk C with joint minimum 1.00R structural room and gross
room above the 8 bps sensitivity floor, the 8-hour outcome was:

| Cohort | Target first | Stop first | Ambiguous same bar | Neither |
|---|---:|---:|---:|---:|
| retained <=0.25 | 38 | 29 | 3 | 0 |
| adverse >=50 bps | 23 | 12 | 1 | 0 |

Ambiguous events are not wins. These are overlapping research cohorts and must
not be added together. The result is gross, in-sample sensitivity evidence;
historical costs, parameter selection and OOS proof remain absent. It permits
walk-forward/OOS work but does not promote C or alter ADR-054.

- v15 domain digest:
  `bf728b3d6c02d8747f71c85330b3bff1f84b0f65fd8b42975a76d20e3cf55416`;
- v15 report digest:
  `d48fb3f32a27abf08f481a2aaed99fc0cf660ca5e74f15d3dc1851c91a394f03`;
- v15 artifact SHA-256:
  `3257dd179ef30cea4cea4dedd8d3b6946acbdb0d84cd8a29e2167cad09b93df5`.

## V16 sealed OOS result

Two hypotheses were frozen before the new archives were fetched. On the sealed
2026-06-01 through 2026-06-19 score window, retained produced 15 target-first
and 28 stop-first events (-0.3023 gross R/event); adverse produced 12 and 24
(-0.3333 gross R/event). Both fail before costs. OOS reuse and parameter
retuning are forbidden; no Failure parameter is selected.

- v16 report digest:
  `ab7cec103abc4c8ffe624c6bb28c7ba29542a50e8549d202f7fd7bf188482e03`;
- v16 artifact SHA-256:
  `b5d8fb1d29c390606a18dd9b13b4e9a42854e282aea79a36d951cc84e59547d9`.

### V16 scope correction

V16 outcome cells were not joined to `MarketContextV1`; ADR-052's mandatory
`not SHOCK` condition was therefore absent from the scored cohort. V16 remains
an immutable, valid result for the two frozen **regimeless** hypotheses, but it
cannot reject the architecture-complete regime-conditioned strategy. Its OOS
window remains sealed and forbidden for retuning.

The corrected development path attaches the causal context at the closed-1h
failure-latch source event, excludes SHOCK from joint outcome evidence and
keeps direction, trendiness and volatility visible in every outcome key. This
is a new development hypothesis and requires a new untouched OOS window if a
precommitted candidate ever survives.

## Rollback

Remove the isolated outcome module/domain/report additions. Collector, live V0,
V4 and Demo state require no rollback.
