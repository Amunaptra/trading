# Development Readiness and Measurement Layer V1

Date: 2026-09-03 (corrected after Codex architecture review)
Status: `PHASES_1_TO_6_DEPLOYED_RESEARCH_ONLY`
Runtime authority: `NONE`

## Deployment verification (TrueNAS, 2026-09-03)

- The reviewed 19-file bundle was copied to `/mnt/SENG/trading`; its local and
  remote SHA-256 matched:
  `ea7dd07ccedaa3123fef0317c132ba6f095dbf8210aaedc20903ab3e56c7499f`.
- A rollback set was created before extraction at
  `/mnt/SENG/trading/_rollback/phase1_6_predeploy_20260903_1045`.
- The complete focused local suite passed `102/102`; remote compile passed and
  the deployed V4 research-overview suite passed `11/11`.
- The optional `shared-feature-snapshot` profile was explicitly activated and
  reached Docker health `healthy`. Its bounded snapshot was materialized from
  the registered shared data owners.
- V4 UI was recreated and `GET /api/research/overview` returned
  `research_only=true`, `runtime_authority=NONE`, snapshot health `HEALTHY`,
  and readiness `NOT_READY` with
  `NOT_READY_COVERAGE_GAP` plus `NOT_READY_WARMUP_INCOMPLETE`.
- Development readiness, liquidation-bin and exact-OI-destruction reports were
  generated from the TrueNAS sources. The first stabilization/reclaim full
  scan was intentionally stopped without publishing a partial file because
  concurrent storage load made completion unbounded; it remains pending.
- Collector and the existing V4 manager/sync/protection/margin services
  remained running. No strategy decision, order, exchange or capital setting
  was changed by this deployment.

## Corrections applied after Codex review

The first implementation pass had several defects Codex's architecture
review caught despite a fully green test suite. This revision fixes all of
them; the sections below describe the corrected (current) semantics only.

1. **Fail-closed chain propagation.** A malformed/unverified liquidation
   event chain used to fall back to an empty row set, which then looked
   identical to "zero events during a covered window" -- a confident,
   valid-looking zero built on unverifiable data. `aggregate_bin` now takes
   an explicit `liquidation_chain_ok` flag; when the chain fails
   verification, every affected bin is `UNAVAILABLE` with
   `UNAVAILABLE_LIQUIDATION_CHAIN_INTEGRITY`, regardless of connection
   coverage. Phase 4 and Phase 5 measurements built on an `UNAVAILABLE` bin
   are themselves forced invalid (`valid: false`,
   `classification_state: UNAVAILABLE`) rather than computing a confident
   number from an untrustworthy anchor point.
2. **Tail-rank warmup was measuring the wrong clock.** It previously derived
   the 30-day warmup reference from the *requested* lookback window's
   earliest timestamp, so a single actually-covered bin inside a 30-day
   request window could read as warmup-complete. Warmup and the percentile
   history pool are now both derived from the actual **consecutive covered
   run** ending at the current bin; any gap (a real coverage gap or a
   broken chain) resets both the elapsed-day clock and the history pool.
3. **Price-bar contiguity was count-only.** `len(frame) < required_bars`
   could pass even with a real gap inside the readiness window, as long as
   enough old bars from outside the window padded the count. Readiness now
   requires the anchored contiguous-tail run (already computed by
   `load_closed_kline_jsonl`) to reach back to `window_start_ms` *and*
   forward to `as_of_ms`; a gap anywhere inside that span breaks the
   anchored run and fails readiness.
4. **The snapshot-service healthcheck was stale-success unsafe.** It only
   checked that the status file itself was freshly written and that
   `last_success_age_ms` was non-null -- a service failing every tick still
   writes a fresh status record each interval and would read as healthy
   forever. The status payload now persists the absolute `last_success_ms`;
   the healthcheck recomputes a live age from it and requires that live age
   to be within bounds, independent of how fresh the status file write
   itself is.
5. **The 48-hour Phase 5 expiry window was an invented threshold.** It does
   not appear in `LiquidationStabilizationForwardMeasurementContractV1`, and
   the operator requires explicit approval before adopting any new
   architecture threshold. `MEASUREMENT_WINDOW_HOURS` and the `expired`
   verdict are removed. `expiry` now reports a plain `hours_since_bin_close`
   measurement plus `state: UNCALIBRATED`,
   `reason: EXPIRY_POLICY_NOT_PREREGISTERED` -- never a fabricated deadline.
6. **Phase 5 flow was comparing the event bin to its own past.** That cannot
   measure post-event stabilization. It is redesigned as
   `measure_post_event_flow`: it walks forward from the event bin through
   strictly completed future 15m bins bounded by `as_of_ms`, and fails
   closed (`valid: false`) at the first uncovered post-event bin rather than
   silently splicing across a gap or reporting a partial series as complete.
7. **Phase 5 only read 1h/4h.** Bounded, source-referenced completed 5m/15m
   OHLC telemetry (`measure_short_horizon_price`) is added -- raw close/
   high/low pass-through, not a second indicator engine -- with an explicit
   `close_time <= as_of_ms` and `close_time >= bin_end_ms` cutoff on every
   lookup.
8. **UNCALIBRATED could be reported over missing flow evidence.** Phase 5
   classification is `UNAVAILABLE` whenever *either* price or post-event
   flow evidence is missing, not only when price is missing.
9. **Non-finite numeric inputs were not rejected.** `nan <= 0.0` and
   `nan != nan` checks let `NaN`/`Infinity` slip through in OI values and
   liquidation notional (a `NaN` OI value would later crash
   `canonical_sha256`'s `allow_nan=False` JSON encoding). Both Phase 3 and
   Phase 4 now explicitly require `math.isfinite(...)` before accepting a
   numeric input, rejecting and flagging (not silently dropping) anything
   else. Phase 4's `observation_sha256` identity now also includes the
   pre/post quality codes, source-observation references, and the event
   bin's coverage status -- not only the raw numeric values -- so two
   different evidence states can never hash identically.

This note maps the five research-only modules implemented under the
operator's phases 1-5 to the frozen architecture they reuse.  None of these
modules introduce a second raw-data owner, a second indicator/regime engine,
a threshold selection, or any setup/LONG/SHORT/order/execution authority.
Every module is read-only or writes only a bounded latest report/snapshot
file, consistent with `SharedMarketDataOwnershipV1` and
`SharedFeatureAndRegimeLayerV1`.

| Phase | Module | Reuses | Output |
|---|---|---|---|
| 1 | `research_lab/alpha_program_v1/development_readiness_v1.py` | `liquidation_stabilization_forward_capture.verify_chain`, `shared_feature_materializer.{load_closed_kline_jsonl, coverage_contains}` | `research_lab/reports/development_readiness_latest.json` |
| 2 | `research_lab/alpha_program_v1/shared_feature_snapshot_service.py` | `shared_feature_materializer.materialize` | `research_lab/runtime/shared_market_feature_snapshot.json` (unchanged path) + `research_lab/runtime/shared_feature_snapshot_service_status.json` |
| 3 | `research_lab/alpha_program_v1/liquidation_bin_aggregator_v1.py` | `shared_feature_materializer.coverage_contains` | `research_lab/reports/liquidation_15m_bins_latest.json` |
| 4 | `research_lab/alpha_program_v1/oi_destruction_measurement_v1.py` | `liquidation_bin_aggregator_v1.build_bins_with_tail_rank` (bin boundaries only) | `research_lab/reports/oi_destruction_measurements_latest.json` |
| 5 | `research_lab/alpha_program_v1/stabilization_reclaim_measurement_v1.py` | `feature_engine.build_causal_features`, `market_context_v0.classify_market_context`, `liquidation_bin_aggregator_v1.build_bins_with_tail_rank` | `research_lab/reports/stabilization_measurements_latest.json` |
| 6 | `execution_layer_v4/ui/app.py` (`research_overview_payload`, `GET /api/research/overview`) | reads the five reports/snapshot above by path, read-only | rendered in `templates/index.html` research panel |

## Phase 1 -- Development readiness

Measures, per symbol: force-order connection-coverage gaplessness, exact
5-minute open-interest key completeness, liquidation event counts, and
closed 1h/4h price-bar contiguity -- all over the window from the later of
(coverage start, OI start) through `as_of_ms`. Price-bar contiguity is
anchored, not count-based: the readiness window is only accepted if the
contiguous-tail run ending at the most recent completed bar reaches back to
`window_start_ms` *and* forward to `as_of_ms`, so a gap anywhere inside the
window cannot be hidden by unrelated bars from outside it. The frozen
30-complete-calendar-day warmup from
`LiquidationStabilizationForwardMeasurementContractV1` is enforced verbatim
(`WARMUP_COMPLETE_DAYS = 30`); no other threshold is invented. A broken
predecessor-hash chain in any of the three raw sources reports
`NOT_READY_CHAIN_INTEGRITY_*` and that source's rows are excluded from
measurement rather than trusted. Output is deterministic for identical
inputs (`report_hash = canonical_sha256(...)`).

## Phase 2 -- Shared feature snapshot service

A restart-safe scheduling wrapper, not a new materializer. Every tick calls
the existing `materialize()` unchanged and atomically overwrites the single
bounded snapshot file already registered in `SharedFeatureCatalogV1.json`.
Failures are caught, logged, and exposed via a bounded status file with
exponential backoff (`interval * 2**failures`, capped); the loop itself
never raises out of `run()`. The status file persists the absolute
`last_success_ms` epoch, and `healthcheck()` recomputes a live age from it
at check time and requires that live age within bounds -- a service that is
failing every tick but still writing a fresh status record every interval
reads as unhealthy, not healthy. The Compose profile
`optional-shared-feature-snapshot` in `deploy/truenas/compose.yaml` is added
disabled by default (mirrors `optional-liquidation`) and requires an
explicit operator decision to start.

## Phase 3 -- 15-minute liquidation bin aggregator

Bins are completed, UTC-aligned, 15-minute windows. A bin's BUY/SELL
notional and counts are reported only when `coverage_contains(...)` proves
gapless connection coverage for that exact bin interval *and* the
liquidation event chain itself verifies; otherwise the bin is `UNAVAILABLE`
(`UNAVAILABLE_DURABLE_CONNECTION_COVERAGE` or
`UNAVAILABLE_LIQUIDATION_CHAIN_INTEGRITY`), never a reported zero. A
non-finite or negative notional value inside a bin's window makes the whole
bin's aggregate untrustworthy: `aggregate_bin` does not silently drop the bad
row and sum only the remaining valid ones, since that would still look like a
confident (if partial) `COVERED` measurement built on unverifiable data. The
entire bin is instead reported `UNAVAILABLE` with `UNAVAILABLE_INVALID_EVENT_DATA`
(the same fail-closed treatment as a malformed timestamp that cannot be ruled
out as belonging to the bin), and it is excluded from tail-rank eligibility
like any other unavailable bin. Tail-rank telemetry (`sell_notional_percentile`) is computed from strictly
earlier bins within the current **consecutive covered run only**: any gap
(uncovered bin or broken chain) resets both the elapsed-day warmup clock and
the percentile history pool, so a request spanning 30 calendar days with
only sparse actual coverage cannot read as warmup-complete. No tail
threshold is chosen or gated on here.

## Phase 4 -- OI destruction measurement

Because a 15-minute bin boundary is always an exact 5-minute grid point,
`bin_start_ms`/`bin_end_ms` are used directly as the pre/post open-interest
lookup keys -- exact match only, never nearest-neighbor or forward-filled.
A missing or internally conflicting exact key fails that side of the
measurement closed (`UNAVAILABLE_MISSING_EXACT_5M_KEY` /
`UNAVAILABLE_CONFLICTING_EXACT_5M_KEY`) and `change_pct` is `None`. OI
values are rejected before indexing if non-finite. The measurement is also
forced `valid: false` whenever the underlying event bin itself is
`UNAVAILABLE` (coverage gap or broken liquidation chain), even if both OI
reference values individually exist -- an OI number tied to an untrustworthy
event-timeline position is not reported as usable evidence. No destruction
threshold is chosen and no trade is classified; the output has no
`confirmed`/`unconfirmed` field.

## Phase 5 -- Stabilization/reclaim measurement

Produces numeric measurements only: post-event liquidation-flow telemetry
(`measure_post_event_flow`, strictly future completed 15m bins after the
event bin, bounded by `as_of_ms`), completed-price reclaim/momentum/
extension/structure telemetry from `FeatureEngineContractV1` at the last
completed 1h/4h bar, bounded raw 5m/15m OHLC telemetry
(`measure_short_horizon_price`), and a `MarketContextV0` regime reference.
`classification_state` is restricted to `UNCALIBRATED` (thresholds not
preregistered -- the default, requires both price *and* post-event flow
evidence to be valid) or `UNAVAILABLE` (either is missing). It can never
report `STABILIZED`, `CONTINUING`, or `EXPIRED`; those require a separately
sealed, preregistered policy per
`LiquidationStabilizationForwardMeasurementContractV1`. The `expiry` field
is elapsed-time telemetry only (`hours_since_bin_close`) plus
`state: UNCALIBRATED` / `reason: EXPIRY_POLICY_NOT_PREREGISTERED` -- there is
no expiry deadline or `expired` verdict anywhere in this module.

The report builder loads and computes each symbol's causal 5m/15m/1h/4h
price/feature context once per fixed `as_of_ms`, then applies only the
bin-boundary availability checks to each output row. This is a computation
cache, not a data cache: it changes no source, timestamp cutoff, indicator,
regime value, classification rule or report identity. Same-input report-hash
parity is required before deployment.

## Phase 6 -- Read-only UI visibility

`execution_layer_v4/ui/app.py` gains `GET /api/research/overview`, which
reads the five files above by path (`read_json` with an empty-dict default;
a missing report surfaces as `"available": false`, never an invented value)
and returns a bounded summary. The Collector UI is untouched. The panel in
`templates/index.html` is labeled research-only / `runtime_authority: NONE`
and adds no action buttons; `static/app.js` polls the new endpoint on its
own 15s interval, separate from the 2s V4 snapshot poll.

## What Codex should verify before any deployment decision

- The Compose profile addition remains inert (`profiles:` gating) and does
  not change any currently running service.
- None of the five report generators are wired into a cron/systemd path in
  this change; they are only importable/CLI-invokable.
- `research_overview_payload()` never fabricates a value for a missing
  report file -- `available: false` plus `None`/empty fields only.
- The reused 30-day warmup constant (Phase 1 and Phase 3, both from
  `LiquidationStabilizationForwardMeasurementContractV1`) is the only
  calendar-time constant in this layer; the previously invented 48-hour
  Phase 5 expiry window has been removed entirely, not merely renamed.
- Re-verify the fail-closed chain-propagation behavior end to end: a
  tampered liquidation-chain record should make Phase 3 bins, Phase 4
  measurements, and Phase 5 classifications all show `UNAVAILABLE`
  consistently for the same evaluation window (covered by
  `test_tampered_liquidation_chain_makes_all_bins_unavailable_not_zero`,
  `test_broken_liquidation_chain_makes_all_measurements_invalid`, and
  `test_broken_liquidation_chain_propagates_to_unavailable_classification`).

## 2026-09-05 Phase 5 computation-cache verification

The original 32-bin-per-symbol production run repeatedly read all 5m, 15m, 1h
and 4h histories and recomputed the same 1h/4h feature context for every bin.
It required roughly five hours and was already stale when it completed. The
report now prepares that causal context once per symbol and fixed `as_of_ms`;
per-bin code still performs the same timestamp and availability checks.

The equivalent TrueNAS run completed in about one minute. File-level hashes
cannot match a report generated later because the report identity intentionally
includes the then-current append-only liquidation and coverage chain heads.
The correct semantic parity check passed: all 32 BTCUSDT and all 32 ETHUSDT
`measurement_hash` values were exactly equal at the same `as_of_ms`, and all
authority fields were unchanged. A new unit test also proves exact prepared vs
direct price-state payload equality; focused local and TrueNAS suites passed
34/34. The deployed module SHA-256 is
`40c81a949a76a3db40454610937a0d26ca802dfd97f8694d375d83dcc90391c1`.

The current fixed-time report contains 32 rows per symbol and correctly marks
all as `UNAVAILABLE`: the controlled restart left a durable coverage gap in the
post-event series, and the newest event bin did not yet have a completed future
bin at the fixed cutoff. No missing evidence was converted to zero and no
strategy threshold or execution authority was introduced.

Signature: `STABILIZATION_REPORT_COMPUTATION_CACHE_SEMANTIC_PARITY_PASS`
