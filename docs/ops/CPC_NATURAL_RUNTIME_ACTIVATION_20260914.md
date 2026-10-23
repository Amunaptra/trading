# CPC natural Demo runtime activation — 2026-09-14

## Scope and authority

- Trading authority: `192.168.100.197:/mnt/SlotEng/Project/trading`.
- Execution venue: Binance USD-M Futures Demo only.
- Mainnet/real capital: forbidden.
- Collector and other TrueNAS projects: outside this change.
- Status at publication: runtime active, current decision WAIT, no natural
  exchange order yet.

## Frozen architecture mapping

| Architecture ownership/state | Implementation | Evidence |
|---|---|---|
| Alpha owns why/symbol/side/zone/invalidation/risk request/provenance/TTL | `cpc_trade_intent.py`, `cpc_intent_producer.py` | `CPCTradeIntentV1` recursively rejects quantity, leverage, margin, order, TIF, price and client-ID fields |
| Execution owns quantity/leverage/margin/order/TIF/client ID | `cpc_execution_plan.py`, `cpc_entry_order.py` | sizing uses worst permitted entry-zone price; 1–20x validation; current card 10x isolated |
| Durable before write | `cpc_execution_journal.py`, `cpc_execution_coordinator.py` | fsync append-only journal and single-writer lock; `INTENT_PREPARED` precedes settings/order writes |
| Restart/duplicate recovery | `cpc_runtime_once.py`, `cpc_execution_coordinator.py`, `cpc_v4_gateway.py` | startup reconciles active capacity; exact terminal then open-order client-ID lookup; expired durable streams can reconcile but cannot submit |
| Actual-fill protection | `cpc_protection_plan.py` | fixed invalidation, actual position quantity, one reduce-only 2R target, deterministic IDs |
| Protection failure | `emergency_close_cpc_position_once` | journalled, exact symbol/side/quantity, reduce-only MARKET close; no unrelated cancel/close |
| No legacy alpha path | imports/tests/source review | natural runtime has no import of `submit_entry_once.build_intent()` |

## Latency correction

The original full snapshot reread and sequential exchange reads could exceed
the 90-second intent TTL. No TTL or strategy threshold was relaxed.

- Full 2160-bar membership is validated once after process start.
- The warmed process maintains the validated event set and reads a bounded
  64-bar tail; the durable store stream head remains in snapshot identity.
- Independent read-only commission/public quote/Demo quote/exchange-info calls
  execute concurrently. Final account guard reads are also concurrent.
- Exchange writes, journal sequencing, settings writes and order submission
  remain strictly serial.

Measured on `.197`:

- previous snapshot rebuild: 46.392s;
- new cold rebuild: 34.296s;
- new warm rebuild: 5.654s;
- previous sequential final guard: about 41s;
- parallel final guard: 9.687s;
- BTC candidate evidence capture: 22.212s.

## Verification

- Local research CPC suite: 119 PASS.
- Local V4 CPC suite: 152 PASS, 21 Windows/runtime dependency skips.
- Local journal suite: 10 PASS.
- TrueNAS `trading-runtime:20260902`, `--network none`, 768MiB/1CPU:
  targeted architecture suite 118 PASS; `run_manage_once.sh` syntax PASS;
  final latency/recovery delta subset 39 PASS.
- Fresh Demo guard: position count 0, open order count 0, open algo count 0,
  ONE_WAY, multi-assets false, ALLOWED.
- After activation: `cpc_runtime_status.json` = WAIT/no eligible symbol;
  Collector and V4 UI healthy, manager and CPC snapshot running, OOM false.

This proves runtime readiness and fail-closed activation. It does not prove
strategy profitability or a natural exchange E2E result.

## Hour-close correction after activation

The first live hour-close exposed an input-delivery bottleneck: only 22 of 478
rankable symbols had the just-closed candle after 49.690 seconds, while 300
WebSocket-triggered REST repairs remained queued. The previous single worker
and one-second global cadence implied roughly eight minutes for the universe.

The correction preserves the architecture contract: WebSocket remains a close
notification only and REST remains the canonical payload. Eight bounded repair
workers start priority requests at 0.1-second cadence, slow HTTP responses may
overlap, background history/funding yields to the close queue, and BTC is first
because every relative-BTC feature depends on it. A read-only live probe
completed 60/60 closed bars in 12.034 seconds without credentials or writes.

Snapshot scheduling now targets hour close +15 seconds and the manager invokes
CPC before legacy lifecycle, then once more only if the immutable snapshot hash
changed during lifecycle. The 80-second process watchdog remains below the
90-second candidate TTL. Local targeted tests passed 22/22. Live capture is
HEALTHY with WebSocket connected, zero queued repairs and zero errors after the
scoped restart. The next fresh eligible close remains the required natural E2E
proof; an expired XPLUSDT candidate was correctly not submitted.

The first fresh close after that change validated partial progress: 63 symbols
were complete at +15 seconds, but the common `relative_btc_12` input was zero
because the BTC WebSocket close had not yet arrived. Decision/runtime therefore
returned UNAVAILABLE/WAIT and sent no order. A dedicated bounded BTC REST close
monitor now checks the expected close once per second until present, using the
same priority scheduler and shared rate-limit backoff. This removes dependence
on WebSocket arrival order without treating WebSocket data as canonical.

Execution also re-reads the clock after exact lookup and verified symbol
settings, immediately before submit. If those operations cross the immutable
TTL, it journals EXPIRED with `intent_expired_after_symbol_settings` and makes
zero submit calls. The regression is included in the 16/16 local
coordinator/runtime/plan pass; both deployed files passed runtime-image compile.

## Rollback

- `/var/tmp/cpc-runtime-before-20260914.tgz`
- `/var/tmp/cpc-runtime-deps-before-20260914.tgz`
- `/var/tmp/cpc-snapshot-fastpath-before-20260914.tgz`
- `/var/tmp/cpc-v4-gateway-sequential-before-20260914.py`
- `/var/tmp/cpc-snapshot-fastpath-before-20260914.tgz`
- `/var/tmp/cpc-demo-policy-disabled-before-20260914.json`

Fast disable: restore the disabled policy or set
`automatic_execution_enabled=false`. This requires no app recreation. Restore
source bundles only after disabling and re-running the network-disabled tests.
