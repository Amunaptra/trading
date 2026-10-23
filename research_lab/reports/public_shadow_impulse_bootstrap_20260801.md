# Public Shadow Impulse Bootstrap - 2026-08-01

## Boundary

- Authority: `NOT_PROMOTION_ELIGIBLE`.
- Execution: `false`.
- V4 connection: `false`.
- Collector/Chronos source: unchanged Binance Futures Demo.
- Public shadow source: `https://fapi.binance.com`.
- Demo candidate membership: forbidden and not read.
- Runtime namespace:
  `research_lab/runtime/public_shadow_impulse/latest.json`.

## Public Universe

The one-shot runner builds membership from the current public
`exchangeInfo` and public `24hr ticker`. It applies the live opportunity
mix targets and excludes stablecoin-base pairs.

- Selected symbols: `97`.
- Bucket targets reached:
  - top volume: `60`;
  - top gainer: `35`;
  - top loser: `35`;
  - top absolute mover: `20`.
- Public kline timeframes per symbol: `5m/15m/1h/4h`.
- Second cycle fetch errors after bounded retry: `0`.

## First Valid Cycle

- Generated: `2026-08-01T08:57:32.129244+00:00`.
- Observations: `97`.
- Plans: `0`.
- States:
  - scanning: `94`;
  - invalidated: `1`;
  - late universe admission: `2`.
- BNBUSDT short impulse failed the frozen 5m concentration/continuity rule.
- FARTCOINUSDT and TUSDT long impulses were older than the frozen 90-second
  entry window and remained non-tradeable.
- No public-shadow plan entered the standard Strategy snapshot or V4 queue.

## Operational Finding

A full 97-symbol, four-timeframe public bootstrap took about four minutes.
This is acceptable for a manual source proof but not yet an efficient
recurring 15m observer. No timer was installed.

Before recurring operation, the lane needs:

1. A bounded public kline cache with incremental closed-bar refresh.
2. Append-only public-shadow event identity and dedupe.
3. A public-only paper lifecycle using next-bar entry, first-passage stop,
   frozen fee/slippage and strategy ATR/MFE trail.
4. A separate closed-trade/read-model report. It must never publish into
   `strategy_layer/runtime/strategy_plans.json` or V4.

Artifacts:

- Runner:
  `research_lab/scripts/run_public_shadow_impulse_once.py`
- Tests:
  `research_lab/tests/test_public_shadow_impulse_once.py`
- Runtime:
  `research_lab/runtime/public_shadow_impulse/latest.json`

Signed: OpenAI Codex - PUBLIC_SHADOW_IMPULSE_BOOTSTRAP_PASS


## Incremental Cache And Event Ledger

Implemented after the bootstrap proof:

- Cache namespace:
  `research_lab/runtime/public_shadow_impulse/cache/`.
- Cache accepts only the same public source URL and stores closed bars only.
- A timeframe endpoint is skipped when its expected latest closed bar is
  already present.
- Full cache bootstrap: `243.48s`.
- Same-bar cached cycles: `61.78s` and `64.47s`, with universe rotation
  additions included.
- Latest cached cycle: `98` observations, fetch errors `0`.

Append-only non-scanning ledger:

- `events.jsonl`
- `event_index.json`
- First live write: `4` unique events.
- AKE, HOME and SKL were late admissions; PAXG failed frozen 5m
  continuity/concentration.
- Scanning rows are not appended.
- Repeated observation identities are not appended twice.

The cache makes a recurring observer operationally possible, but no timer is
installed yet. Paper lifecycle ownership remains incomplete; installing a
timer before next-bar entry, cost, stop-first and close-state persistence
would collect candidates without measurable outcomes.

## Paper Lifecycle And Scheduled Observation

The public-only lifecycle is now implemented in
`research_lab/scripts/run_public_shadow_impulse_lifecycle_once.py`:

- Entry is taker-adverse at the first 5m open at or after the event is
  actually available in the append-only ledger.
- CostModelV1 is hash-pinned to `27c971b8...`; both-side taker fees and frozen
  spread/slippage bounds are applied.
- Intrabar ambiguity is conservative: stop first.
- MFE/MAE and first-passage R use only the observable path before exit.
- The strategy-owned 15m ATR/MFE trail is computed from closed 15m bars and
  becomes effective only on the next 5m bar.
- Funding uses public funding events and the last closed 1h close available at
  each funding timestamp. Missing mark coverage is excluded.
- Closed trades and exclusions have separate append-only ledgers and indexes.
- Symbols with active paper events are refreshed independently of current
  universe membership.

Golden/leakage tests: `12/12 PASS`.

The first scheduled cycle produced four real `entry_ready` events. It also
exposed an availability leak: the 15m decision closed at 12:45 local, while
the observer published after its public fetch at 12:47. Using the theoretical
12:45 next-bar open would have been retroactive. The availability index was
therefore added before any close was recorded. For the four first events:

- conservative first-seen time: `12:50:52` local;
- earliest eligible paper entry: `12:55:00` local;
- all four remained `pending_entry` at the proof cycle;
- no V4 plan or intent write occurred.

Scheduling:

- `public-shadow-impulse.timer` is enabled and active;
- calendar: every closed 15m bar at `:00/:15/:30/:45 + 5s`;
- the pipeline is flock-protected and runs observer then lifecycle;
- outputs remain `NOT_PROMOTION_ELIGIBLE`, `execution_enabled=false`, and
  `v4_connected=false`.

Signed: OpenAI Codex - PUBLIC_SHADOW_IMPULSE_LIFECYCLE_TIMER_PASS

## Real Latency Repair And Cohort Boundary

The first seven accepted paper signals exposed a timestamp ownership defect.
The observer fetched the full public universe, then evaluated every symbol
with the cycle start timestamp. A two-minute fetch therefore appeared as a
few seconds of signal delay and could pass the frozen 90-second admission
window.

Independent first-seven audit:

- HOME and ZEN entered about 1% below their long signal references and touched
  the inherited stop in the first eligible 5m bar.
- 1000SHIB did not touch stop in its entry bar, but stopped in the next bar.
- ORDI was published about 163 seconds after decision, beyond the 90-second
  contract, despite being admitted under the old cycle-start timestamp.
- Pre-fix closed net for HOME, ZEN and 1000SHIB was about `-3.3688 USDT`.
- These observations cannot be used as clean strategy evidence because their
  admission latency contract was wrong.

Repair:

- Each symbol is now evaluated immediately when its public fetch future
  completes, using that actual evaluation time.
- Non-scanning events are appended immediately instead of waiting for the
  slowest symbol in the universe.
- Runtime records `public_evaluated_at/public_evaluated_time_ms` and ledger
  availability separately.
- A live post-fix manual cycle produced `89` observations, `0` plans and `6`
  correctly late events; measured delays were `810-1732s` for the stale
  signals visible in that mid-cycle run.
- Lifecycle output now carries `measurement_eligible` and
  `measurement_cohort`. All seven pre-fix events are explicitly
  `pre_real_latency_fix_unverified` and excluded from future edge metrics.

Verification: `14/14 PASS`; observer/lifecycle remained public-only and did
not write V4 order intents.

Signed: OpenAI Codex - PUBLIC_SHADOW_REAL_LATENCY_COHORT_PASS
