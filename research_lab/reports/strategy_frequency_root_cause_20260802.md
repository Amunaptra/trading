# Strategy Frequency Root-Cause Audit - 2026-08-02

Authority: live runtime, canonical V4 closed trades and Binance Demo exchange
write acknowledgements. UI is not a truth source.

## Correction

The earlier statement that ADAUSDT was the last opened trade was incorrect.
It was inferred from the current open-position snapshot, which cannot represent
positions that opened and closed earlier in the day.

- ADAUSDT order intent: `2026-08-02T05:31:04.506554Z`.
- 1000PEPEUSDT entry: Binance Demo IOC `FILLED` at
  `2026-08-02T06:31:29.035Z`.
- 1000PEPEUSDT close: `2026-08-02T08:07:46.078Z`, profit lock.
- 1000PEPEUSDT net PnL: `+0.70928933 USDT` after `0.16042096 USDT`
  commission.
- At `2026-08-02T18:59:22Z`, no new position had opened for about 12 hours
  28 minutes after the 1000PEPE entry, and no new position had opened during
  the 10 hours 51 minutes after its close.

## Was The Market Quiet?

No. Current Collector universe: 77 symbols; 76 had at least 45 closed 15m bars
covering the post-ADA interval. Within those 76 symbols:

- 52 traded through a range of at least 3%.
- 41 traded through a range of at least 5%.
- 36 traded through a range of at least 8%.
- 32 traded through a range of at least 10%.
- Median high/low range: 7.321%; median absolute close return: 2.675%.

Examples: 1000RATS 71.02%, KOMA 58.58%, AIO 55.72%, BLESS 48.80%,
UB 44.05%, TAKE 37.24%, BEAT 33.52%, PTB 32.41%.

## Funnel Since ADA

The strategy event ledger contained 37 `entry_ready`/plan observations:

- 31 Regime Impulse observations, but that engine had no execution authority
  and was subsequently retired after negative results.
- 5 Continuation plans after the ADA cutoff: 1000PEPE filled; VANRY expired
  at V4 after exceeding the 180-second age contract; AIO/XAN reached V4 but
  were unexecutable against Demo due market-source parity/quote failures;
  TAKE was observation-only after containment and then revoked.
- 1 Sweep plan, IDOL, reached V4 but was rejected pre-submit: Demo quote
  spread 9.595% versus contract maximum 0.20%, with 17.505% adverse distance
  from plan entry.
- Failure-Reversal produced zero `entry_ready` plans.

After the 1000PEPE intent, `order_intents.jsonl` contains no new intent. The
current two-engine snapshot has 74 observations per engine and zero plans:

- Sweep: 72 scanning, 1 FVG waiting retest, 1 invalidated.
- Failure-Reversal: 66 scanning, 7 direction conflict, 1 invalidated.

## Root Cause

1. Strategy-class coverage is too narrow. The active engines look only for a
   sweep-reclaim-FVG retest or a failed 1h breakout with opposite 4h structure.
   Most observed movers were expansion/impulse/trend events that neither active
   engine owns.
2. Candidate-to-exchange parity is broken for part of the Demo universe.
   Public/reference geometry and Demo quotes can differ enough that otherwise
   valid plans fail spread, slippage or basis contracts. This is correct
   fail-closed execution but should be excluded upstream, before plan ranking.
3. The 180-second plan lifetime can expire valid plans after several decision
   cycles. VANRY is the direct example. This is secondary to missing strategy
   coverage and must not be widened without an entry-validity model.
4. Frequency cannot be repaired by leverage, margin, or loosening the retired
   negative Continuation engine. Those change exposure, not edge or coverage.

## Required Direction

- Keep Continuation retired.
- Keep Failure V1 unchanged for its small forward cohort; do not broaden it.
- Add an upstream public/Demo parity eligibility snapshot so strategy ranking
  uses symbols that can actually execute on Demo.
- Design a distinct expansion-pullback-retest state machine: 15m expansion is
  detection only; entry requires a later 5m/15m pullback, reclaim and renewed
  participation. It must not revive direct Impulse chasing.
- Measure the target funnel explicitly: mover detected -> pullback armed ->
  reclaim ready -> V4 candidate -> submitted -> filled -> protected -> closed.

No runtime/config change was made by this audit.

