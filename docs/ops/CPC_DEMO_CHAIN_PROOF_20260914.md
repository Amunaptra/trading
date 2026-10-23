# CPC demo execution proof — 2026-09-14

## Result and limits

Synthetic engineering test succeeded on Binance Futures DEMO, using staged
CPC entry/protection changes with existing V4 functions. It is not a natural
CPC signal, profitability result, or automatic-engine activation.

Run: `cpcprobe_bf601522b54ff8d7` (2026-09-13 21:03 UTC / local 00:03).
Host: TrueNAS .197; image `trading-runtime:20260902`.

| Step | Exchange/runtime evidence |
|---|---|
| Preflight | Demo hostname, flat account, no orders/algos, one-way mode |
| Entry | ETHUSDT long LIMIT IOC, 0.077 ETH, order 16793569541, FILLED |
| Fill | Position average 2512.412987; approved worst fill 2513.34 |
| Risk | 10x ISOLATED verified through symbolConfig; max 1.5 USDT stop risk |
| SL | 2494.02, STOP_MARKET, reduce-only 0.077; algo 1000000204334159 |
| TP | 2551.98, one TAKE_PROFIT_MARKET, reduce-only 0.077; algo 1000000204334198 |
| Reconcile | PROTECTED_OPEN; stop_count=1, tp_count=1, wrong_side_count=0 |
| Exit | Explicit reduce-only market close order 16793569723; subsequent position read flat |
| Cleanup | Only owned SL/TP cancelled; independent final reads positions/orders/algos all empty, HTTP200 |
| Services | Four paused Trading writers restored; running=true, paused=false |

Collector and other NAS projects were not paused or restarted. Dynamic
break-even/profit-lock and actual price-triggered TP/SL exits were NOT tested.
Partial fill is unit-tested, not demonstrated by this full-fill execution.

## Architectural fidelity

Against `CPC_V4_ADAPTER_REVIEW_20260912.md` (ADR-CPC-DEMO-001 / DATA-002):
kept distinct CPC identity, 1.25 ATR stop, one full-quantity 2R target and no
legacy two-target/BE/profit-lock policy. Test exited early solely for engineering
cleanup; it does not constitute a 24h strategy-outcome observation.

The test tightened entry tolerance to 3bp within the delegated 15bp maximum.
It did not loosen the 0.25R estimated-cost limit or increase size/leverage.
Real account taker commission was 0.0004. Estimated cost is not realized cost.
Automatic policy remains disabled and still needs its own execution calibration.

## Fixed/discovered issues

- Corrected probe's erroneous 1 ATR stop and outward IOC rounding.
- Quote freshness uses exchange event time bounded by receipt, not request
  start. One measured REST request took 5920ms while its returned event was
  only 1505ms old. Fee is fetched before the final quote.
- CPC IOC fill classification is separate from legacy two-target pricing.
- Initial CPC SL keeps a deterministic identity rather than being classified
  as a repair and assigned a random timestamp-derived ID.
- Existing V4 `exchange_info_cache_path` pointed to an absent file, confirmed
  inside the live container. Captured actual DEMO exchangeInfo, validated via
  V4 loaders, and created that missing runtime file without overwriting anything.
  SHA256: `0cb09ee7a11f26fde80d7ca2d95ae6b2bf88a0723125c2dc428d5aafadf1b940`.
  ETH loader now returns tick .01, quantity step/minimum .001.

## Remaining before automatic CPC operation

1. Durable natural queue writer and consumer lifecycle: reserve → submit
   write-ahead → exchange reconciliation → release/cooldown; no duplicate sends.
2. Scoped deployment of reviewed CPC modules (currently staged, not live files).
3. Keep demo exchange filters fresh; the missing-file repair is a snapshot,
   not proof of an operational refresh producer.
4. Reduce and measure the protection hot-path delay. This test's entry ACK
   was 21:03:12 UTC, protection submission started 21:03:24, and both protection
   ACKs were recorded 21:03:35. Correct protection is proven; low latency is not.
5. Triggered SL/TP, uncertain-submit/restart and natural-signal forward testing.

## Evidence, rollback and ownership

Remote journal/result: `/var/tmp/cpc-demo-probe-20260913/` with the run prefix.
Local copies: `tmp/cpc-demo-evidence-20260914/`.
Staging: `/var/tmp/cpc-stage-20260913`; no automatic execution service installed.
Live V4 source backup: `/var/tmp/cpc-v4-baseline-20260913.tgz`; no live source
file replacement in this test. Only live runtime creation was the missing
`execution_layer_v4/runtime/exchange_info.json`; prior state was absent.
If reverting that cache repair is required, preserve it in quarantine and
restore the prior absent state; do not overwrite unrelated newer snapshots.
