# CPC data rollout — 2026-09-11

Authority: ADR-CPC-DEMO-001 and ADR-CPC-DATA-002. Operator requested motor
startup and continuation. Public source data, Binance demo execution only.

## Deployed behavior

Shared public capture owns public closed 1h candles and settled funding.
Existing shared liquidation collector remains the sole OI owner, now using
525-symbol public membership through research_lab/config/shared_oi_capture.json.
Liquidation scope remains BTC/ETH. Shared public cache is bounded per symbol,
raw receipt-partitioned logs are common source data, not per-strategy copies.
CPC snapshot materializes features/decision diagnostics, execution_authority=NONE.

Frozen momentum, participation, taker, OI and funding formulas were not changed.
No CPC V4 order adapter has been activated. Risk/TTL/rebase work remains open.

## Verification and incident record

- Runtime image trading-runtime:20260902: 47 CPC tests plus 47 capture/source/OI
  tests passed before deployment. Missing historical test-reference files were
  added to isolated staging before the successful run; no historical data changed.
- Actual exchangeInfo also includes dated futures. Strict perpetual symbol
  validation applied before eligibility filtering blocked the universe; fixed,
  with 9 protocol tests passing. Dated futures are excluded, duplicate conflicts
  still rejected. Source environment is not rewritten.
- TrueNAS job 4740 failed waiting for unhealthy public capture. Other Trading
  containers were recreated by app.update, contrary to the expected scoped
  update. This must not be called a zero-restart deployment.
- Job 4877 failed after a rollout-helper regression omitted the public capture
  bind mount. The mount was restored; job 4884 succeeded. This was a deployment
  error, not an indicator/strategy failure. No changes to other NAS projects.
- Capture/snapshot subsequently healthy: ~1.02 million candles and 14,781
  funding records captured; 510 symbols initially had candle features.
- OI scope extension: 22 tests PASS locally and in the runtime image; hash
  verified install, only liquidation-collector restarted. First live sample:
  scope SHARED_PUBLIC_UNIVERSE, 525 symbols, 8,745 records/54 requests,
  errors=0, scope_error=null; CPC OI rank defined for 17 symbols at that instant.
  This is partial warmup, not full coverage certification.
- WebSocket probe with all 525 subscriptions returned close 1008 Payload too
  long. Split SUBSCRIBE into 100-symbol frames with 0.5s spacing. Seven related
  scheduler/receipt regressions PASS. Only public capture restarted.
- Missed BTC hour close blocked every relative-BTC rank during REST rotation.
  Added a once-per-minute idle repair check using the same request limiter
  and the independent latest-only path. Scheduler suite 7 tests PASS including
  missed-BTC-close regression. This does not alter prices or decision cutoffs.
  Backup: shared_public_capture.before-btc-repair.py in the OI backup directory.

## API budget

Observed exchangeInfo REQUEST_WEIGHT limit 2400/min; pre-rollout response
reported used weight 133. At one request/second and candle limit1000, the new
capture contributes at most roughly 300 candle weight/min. Funding is part
of the same paced stream. OI owner separately paces at one request/second.
This does not coordinate unrelated clients on the same external IP.
Official reference: https://binance.github.io/binance-connector-js/classes/_binance_derivatives-trading-usds-futures.DerivativesTradingUsdsFuturesRestAPI.MarketDataApi.html

## Rollback

Host backups: /var/tmp/cpc-data-20260910/backup and
/var/tmp/cpc-oi-20260911/backup. Module hashes/existence are in manifest.json.
Original compose.before-public.json is the pre-CPC rollback config; later
retry files were overwritten during failed attempts and are not a trustworthy
sequence of distinct checkpoints. Helper now generates unique backup names.

For OI: restore its backed-up module, disable the enabled shared OI config,
restart only ix-trading-liquidation-collector-1. Existing raw OI remains intact.
For WebSocket: restore shared_public_capture.before-ws.py and restart only
ix-trading-shared-public-capture-1. This restores the prior known limitation.
To stop CPC data work: stop public-capture and cpc-snapshot, keeping existing
V4 protection/reconciliation running. Prevent autostart in a planned App
configuration change; app.update entails a whole-Trading restart.
