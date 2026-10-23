# ADR-CPC-EXPLOSION-TELEMETRY-005

Status: LOCAL IMPLEMENTATION, NOT DEPLOYED. Authority: NONE. Economic validation: NONE.

## Decision

Add a read-only, zero-authority **EXPLOSION telemetry lane** that observes sudden
crypto liquidity/momentum breakouts which the normal CPC fixed-core liquidity
rule (720 continuous 1h bars, full 7d coverage, 30d median daily quote volume
>= 10M USDT, top-75% rank) intentionally excludes. The CPC rule is unchanged.
This lane runs in parallel and only *records*.

Motivating case (kept as a regression fixture): the closed-1h snapshot at
`2026-09-25T18:59:59.999Z` evaluated `PHAUSDT` as VALID and extreme in momentum
(0.9903) but CPC marked it INELIGIBLE (`liquidity_ineligible`, `taker_threshold`,
`oi_rank_threshold`): 30d median daily quote 3,904,449 (<10M) while the latest 1h
quote volume was 20,565,326; 7d coverage 1.0; history continuous; signed taker
0.0913; OI-change rank 0.1107. It was in the universe and diagnostics but not the
eligible pool. The lane must observe this shape without changing eligibility.

## Zero-authority boundary

The lane never: creates or edits CPC candidates/pools, intents, plans, orders,
reservations or journals; changes sizing or gates; is read by CPC, V4 or the
Collector; touches Collector code/config/services; makes any signed or
credentialed exchange call; or claims validation. Every observation carries
`runtime_authority=NONE`, `execution_authority=NONE`, `eligible_for_execution=false`,
`chase_permission=NONE`, `economic_validation=NONE` and
`hypothesis_label=EXPERIMENTAL_UNVALIDATED_OBSERVATION_HYPOTHESIS`.

Enforced by source-level tests (no imports of CPC decision/gateway/queue/journal/
portfolio/acceptance, V4, Collector, shared public store or capture; no order,
credential, signature or POST literals; only GET) and by a runtime test that hashes
seeded CPC/V4/Collector files before and after a cycle and checks that only
`research_lab/runtime/cpc_explosion_telemetry_*` and
`data_lake/research/cpc_explosion_telemetry_v1/` are created.

## Data flow

```
Binance USD-M public REST 5m klines (GET, budgeted)  ─┐
shared 5m OI log tail (read-only, causally filtered)  ├─► cpc_explosion_telemetry  (pure score)
cpc_feature_snapshot.json + cpc_decision_snapshot.json ┤        │
public GET /fapi/v1/exchangeInfo (one GET, tradeability) ┤     ▼
cached Demo exchange_info.json (compat field only)     ┤   cpc_explosion_telemetry_service
public bookTicker (one bulk GET)                      ─┘
                                                              │
   history (append-only, partitioned by UTC date)  ◄──────────┤──► bounded ops snapshot (atomic)
   data_lake/research/cpc_explosion_telemetry_v1/             research_lab/runtime/
     observations/date=YYYY-MM-DD.jsonl                         cpc_explosion_telemetry_latest.json
     outcomes/date=YYYY-MM-DD.jsonl                             cpc_explosion_telemetry_status.json
                                                                       │
                                                                       ▼
                                          execution_layer_v4/ui  GET /api/cpc/explosion (allowlisted)
```

Files: `cpc_explosion_telemetry.py` (pure), `cpc_explosion_telemetry_input.py`
(live read-only sources), `cpc_explosion_telemetry_service.py` (cycle, ledgers,
read model), `run_cpc_explosion_telemetry_once.py` (cron entry),
`research_lab/config/cpc_explosion_telemetry_v1.json` (experimental parameters).

Source of truth: liquidity/momentum/OI-rank context comes from the CPC artifacts
(no second liquidity computation). 5m volume/taker fields come from public REST
because the Collector's 5m candles carry only OHLC and base volume (no quote
volume, no taker-buy) and the Collector must not be touched. Hot path: nothing.
Cold path: everything here. UI reads two small files, never history.

## Score (experimental, config-driven)

`total = sum(weight_i * score_i)` over components that are OK. Weights 30/25/20/15/10:

| Component | Definition (5m, latest closed bar t) | Ramp to [0,1] |
|---|---|---|
| volume_acceleration (0.30) | mean quote vol of last 3 bars / median of the prior 36 (floored at 1,000 USDT/bar, flag `baseline_floored`) | ln(ratio) over [ln 1.5, ln 6] |
| price_impulse (0.25) | abs(close_t - close_{t-3}) / ATR14 measured strictly before the impulse window | [1, 4] ATR |
| taker_flow_acceleration (0.20) | directional taker imbalance of last 3 bars minus that of the prior 36 | [0.05, 0.40] |
| oi_acceleration (0.15) | 15m OI (quantity) change / median abs 15m change over the prior 24 (floor 0.001); positive only | z over [1, 5] |
| compression_breakout (0.10) | 0.5 x compression of the 12 pre-impulse bars + 0.5 x close beyond their extreme | range/ATR [5 -> 0, 2 -> 1]; distance [0, 1] ATR |

Missing components contribute nothing, are listed in `missing_components`, and are
never imputed or renormalised (`score_upper_bound = total + missing_weight` shows
the best case). Trigger threshold 0.70 is an observational hypothesis. Not a hard
AND of components. Only two hard diagnostic eligibility conditions exist:

1. 5m data validity: contiguous, closed, causal, OHLC-consistent, last bar == decision bar.
2. Exchangeability/cost observability: symbol `TRADEABLE` in the **current public**
   USD-M exchange info (one anonymous `GET /fapi/v1/exchangeInfo` per cycle;
   status `TRADING`, `PERPETUAL`, quote `USDT`) and an observable BBO spread <= 20 bp.
   Failure yields `TRIGGERED_INELIGIBLE`, still recorded. A failed or truncated
   public read (< 50 rows) is `UNKNOWN`, never `NOT_LISTED`, and marks the job DEGRADED.

Demo compatibility is a **separate, non-gating field**
(`exchangeability.demo_compat`, `data_quality.demo_compat`,
`counts.demo_compat_counts`): `TRADEABLE` / `NOT_TRADEABLE` from the cached Demo
`execution_layer_v4/runtime/exchange_info.json` only while that file is fresh
(<= 7 days); a stale (the live canary saw 11 days), unreadable or absent cache is
`UNKNOWN` for every symbol with a reason, and a `demo_compat:UNKNOWN` diagnostic.
The lane never claims Demo compatibility from a stale cache and never lets it
block observational eligibility. Live Demo truth remains at the CPC gateway.
Rationale: the first canary made the stale cache a hard gate, so all 132 evaluated
symbols became `not_exchangeable:UNKNOWN`.

`trigger_status`: `UNAVAILABLE | NOT_TRIGGERED | TRIGGERED | TRIGGERED_INELIGIBLE`.

## Causality and time

`decision_time` = close_time of the latest closed 5m bar (`boundary - 1`, same
convention as the 1h decisions). The cycle evaluates the latest *settled*
boundary (`settle_ms` = 10 s after close, because Binance has revised
just-closed candles within milliseconds); the runner sleeps the remainder of that
window when cron fires on the boundary, so evaluation lands at about boundary + 10 s
instead of a full boundary late. `knowledge_cutoff_ms` is the read time
and never precedes the decision. Bars with `close_time > decision_time` are
dropped. OI samples must be on the 5m grid, stamped <= decision, *received* <= the
knowledge cutoff, and at most 15 min old. Hourly context stamped after the
decision, or received after the cutoff, is rejected as `FUTURE_CONTEXT`. The BBO
spread is measured at read time and labelled `measured_after_decision_ms`; it is
not decision-time truth.

## Liquidity divergence and late entry

`liquidity_divergence.divergence = normal_30d_failed AND current_liquidity_accel_passed`
(volume score >= 0.5 and rolling 1h quote >= 2M USDT). Recorded per observation,
together with the CPC row's own eligibility flag, 30d median, 7d coverage and,
when the decision artifact aligns, CPC's rejection reasons.

`extension` records the breakout level, distance beyond it in ATR, 60m run-up (ATR
and %), bars beyond the level and `late_entry_risk` FRESH / EXTENDED / MATURE.
Detection is not permission: `chase_permission` is literally `NONE`.

## Persistence, idempotence, bounds

- Observation id = hash(schema, symbol, decision_time): one immutable record per
  symbol per boundary, first-write-wins. A rerun, a restart or a lost status file
  cannot duplicate or rewrite it. A same-boundary rerun is skipped outright when
  the status file shows a complete evaluation; a lock file prevents overlapping cron runs.
- Only TRIGGERED / TRIGGERED_INELIGIBLE and near misses (score >= 0.50) are
  persisted, at most 10 per cycle (highest score first) so history growth is
  bounded (worst case ~8 MB/day; typically far less). All evaluated symbols are
  still counted in the snapshot.
- Forward outcomes are separate append-only records keyed `observation:horizon`
  for 5m, 15m, 1h, 4h: forward return, MFE/MAE (price and ATR units, direction
  adjusted), and whether a closed-5m retest (low within 0.25 ATR of the breakout
  level) and later resume (close beyond the retest bar's extreme) appeared. A
  window is reported only when every bar is closed, contiguous and known; after a
  30 min grace an incomplete window becomes an explicit `EXPIRED_INCOMPLETE`.
  State is derived from the ledgers, so there is no separate pending store to lose.
- The ops snapshot is atomic and bounded (20 top signals, 40 recent observations,
  40 reason keys, <256 KB read guard). History is never a UI input.
- Torn JSONL tails are isolated, not fatal.

## Observability

`status.json`: health_state (HEALTHY/DEGRADED/DISABLED), updated_at_ms (job
freshness), decision_time, evaluation_complete, universe/evaluated/triggered/
unavailable counts, reason counts, request budget (`requests`, `deadline_hit`,
`rate_limited`), hourly-context error, history appended counts, duration, errors.
`latest.json`: counts (incl. liquidity_divergence, missing-component counts),
reason counts, top signals, recent observations with matured outcomes, 24h outcome
summary. The API marks a job older than 15 min as `STALE`.

## Failure modes

| Failure | Behaviour |
|---|---|
| REST 418/429 | stop all further requests, `rate_limited`, evaluation incomplete, DEGRADED; next boundary retries |
| Deadline / request cap | unreached symbols `bars_unavailable:budget_exhausted`; order rotates per boundary so no symbol is starved |
| 418/429 on exchangeInfo or bookTicker | latched for the cycle: every later request is skipped as `rate_limited` |
| Hourly context unreadable | universe falls back to public-exchange-info TRADEABLE symbols; `hourly_context=MISSING`; DEGRADED |
| Public exchange info failed/truncated | public state `UNKNOWN` (ineligible diagnostic), `status.exchange.public_error`, DEGRADED; never asserts NOT_LISTED |
| Demo cache missing/stale (>7d) | `demo_compat=UNKNOWN` with reason; no effect on eligibility |
| OI log absent/stale/gapped | `oi_acceleration` MISSING with reason; score not inflated |
| Crash mid-append | torn line isolated; observation re-derived next boundary; ids deduplicate |
| Process overlap | lock file; stale lock reclaimed after 10 min |

## Known limits (do not paper over)

- OI hash-chain is not re-verified here (owned by the CPC snapshot service); rows are validated per record.
- Observational eligibility uses *public* tradeability; it is not proof the Binance Demo venue lists or fills the symbol. `demo_compat` is a cache approximation and is `UNKNOWN` when stale; live Demo truth remains at the CPC gateway.
- The decision artifact and feature snapshot are replaced separately; CPC reasons are attached only when the symbol sets match exactly.
- Public-IP load: see "Fetch capacity" below; weights quoted there are Binance's documented values and were not measured from this host.

## Fetch capacity and public-IP load

The first live canary evaluated 132 of 516 symbols in 159.8 s (`deadline_hit`,
134 requests) with 4 workers: at roughly 4.7 s effective latency per request four
workers issue only ~0.85 request/s, so pacing (0.12 s) was never the limit;
concurrency was.

Shipped design (all in `fetch` config, validated at load):

- `workers=32` bounded concurrency, global start-slot pacing `0.05 s` (max 20 requests/s), per-request timeout 5 s, cycle deadline 150 s, hard cap 700 requests/cycle.
- `load_config` rejects any config whose worst-case makespan for `planned_universe=560` symbols exceeds 80% of the deadline, where worst case assumes every request takes the full timeout (`assumed_latency_seconds=5`) and makespan = max(ceil(n/workers) x latency, (n-1) x pacing + latency). Shipped: max(18 x 5, 559 x 0.05 + 5) = 90 s <= 120 s. The old live shape (4 workers) computes to 700 s and is rejected.
- Deterministic tests schedule a 516-symbol cycle through the real slot/pacing code and a list-scheduling simulation: 17 waves, about 26.75 s (pacing-bound) at 1 s latency, 85 s worst case at 5 s, both inside the deadline; the old configuration exceeds it at the observed latency.
- 418/429 handling is unchanged and latched: the first such response (on any endpoint) stops every later request; with 32 workers at most one request per worker can already be in flight. A rate-limited boundary is not retried until the next boundary.

Load per 5-minute cycle on the public IP (documented weights): 516 klines requests (limit 48, weight 1 each), one exchangeInfo (weight 1), one all-symbol bookTicker (weight 5), plus at most 120 forward-outcome klines requests, about 640 weight per cycle. Peak issue rate is capped at 20 requests/s (about 1,200 weight/min for roughly 26 s), average about 130 weight/min. That is under the conventional 2,400 weight/min default for USD-M and far under the 6,000/min observed in Demo exchange info; the design deliberately assumes the lower figure and does not rely on any signed or Demo call. Public capture (1 req/s) and OI sweeps share the IP; confirm live headroom via response headers before raising `workers` or lowering `pacing_seconds`.
- The regression fixture uses the recorded live 1h numbers with a *synthetic* 5m tape; there is no recorded PHA 5m tape locally.

## Promotion criteria (all required before any use beyond telemetry)

1. At least 30 independent forward days of history, with the config hash frozen; no threshold tuned on the observed sample.
2. Costed forward expectancy (fees, measured slippage, spread) net positive with a confidence interval excluding zero for TRIGGERED, against the near-miss control (0.50-0.70) and a matched non-triggered baseline; stratified by `late_entry_risk` and regime.
3. Proven capture: share of MFE realisable under the same closed-5m retest/resume discipline that CPC uses, not at the detection print.
4. Demonstrated tradeable liquidity: exchangeable, spread within ceiling, capacity for the intended size.
5. Independent Codex review of causality and leakage plus a separate operator decision and ADR. Any promotion is a new strategy lane with its own risk contract; this telemetry never becomes an execution input by itself.

## Rollback

Delete the cron entry. Nothing consumes the outputs, so no service change is
needed. History under `data_lake/research/cpc_explosion_telemetry_v1/` may be
retained or deleted. The `/api/cpc/explosion` route degrades to `available=false`
without the sidecar files.

## Addendum: forward target-path lane

The aggregate forward outcomes above start at `decision_time` and are **not** executable target proofs (the observation becomes known later). A separate, additive, zero-authority lane that freezes one hypothesis per explosion episode and tracks 1R stop / 2R target on closed 1m bars from the observation's knowledge time and a fresh BBO is specified in `ADR-CPC-EXPLOSION-TARGET-PATH-006.md`. Nothing in this ADR changed.

## 2026-09-27 deployment addendum

The computation host moved from the TrueNAS trading host to AI/Nomic host
`192.168.8.61`; the contract, scoring and authority did not change. The main
closed-5m scan remains every five minutes. Only the already-frozen forward
target path refresh is now attempted every minute on closed Public 1m bars.
TrueNAS supplies bounded read-only snapshots and receives three bounded UI read
models atomically. The two host jobs share a non-blocking host-level lock across
input sync, ledger writes and output sync. TrueNAS cron id `5` is disabled but
retained as rollback; it must not run continuously beside the `.61` timers.
