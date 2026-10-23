# Successor V2 — actual V4 Demo dispatch

Date:2026-10-05 local. Authority:192.168.100.197,/mnt/SlotEng/Project/trading.
No mainnet, Collector change, old CPC activation or strategy-threshold change.

## Source and ownership map

| Stage | Owner / durable truth | Completed proof |
|---|---|---|
| Signal | Coverage32, original closed5m plan, source NONE | Original close+15s, sealed membership/policy |
| Demo permission | V4 config/successor_demo_activation_v2.json | Separate ACTIVE_DEMO wrapper |
| Allocation | successor_allocation_v2, authenticated account/brackets/fees |10 account slots,100notional,5–20x isolated |
| Pending/unknown | runtime/successor_reservations_v2.sqlite3 |BEGIN IMMEDIATE, FULL durability, no TTL replay |
| Entry | successor_demo_consumer_v2 in existing manager |Same existing /tmp/execution-layer-v4-write.lock |
| Fill ownership | Exact IOC lookup + exact current position |ACK is not fill; quantity/side/entry matched |
| Position record | Existing runtime/order_intents.jsonl |fsync, bounded-tail idempotent append |
| Initial protection | Existing V4 protection_plan/Algo builder |Original SL + one full fixed TP verified on exchange |
| Ongoing lifecycle | Existing lifecycle/profit-lock owners |Code/global settings unchanged |
| Closure | Existing sync_closed_trades_once + DuckDB materializer |Explicit source cohort, active successor priority |
| UI | Bounded separate consumer status |No exchange calls/history scan from UI |

The source remains research/NONE. Its outbox's historical consumer_state string
is NOT execution truth; current truth is runtime/successor_demo_consumer_v2.json.
No renewal from restart, publication time, quote or settings update. Limit IOC
only, no MARKET entry fallback. MARKET is only exact owned reduceOnly safety/test
closure. Stable client ID csv2_<candidate30>; no retry after uncertain submission.

## Risk / declared engineering allowances

User limits:at most10 simultaneous account positions including pending/unknown;
100USDT TOTAL POSITION NOTIONAL maximum, NOT margin multiplied by leverage;
5–20x selected from current Demo maintenance brackets and original stop geometry.
ISOLATED. Strategy owns stop/target; stop-USDT loss varies with final quantity.
No fixed1.5USDT risk target. Selected100 ceiling is explicit in V4 wrapper;
step rounding/minimums can reduce it. Missing affordability does not change SL.

Explicit conservative engineering policy:one original-stop R estimated liquidation
headroom; actual per-symbol taker fee, worst geometric exit notional,6bp roundtrip
slippage allowance. Retain3bp IOC band,20bp spread,0.25R basis,2s quote. Source's
existing cost/net-target criteria also apply to computed Demo entry cost. These
are published allowances, not optimized/proven winning strategy parameters.
Liquidation selection is an ESTIMATE; margin/leverage settings are exchange
verified. No economic success claim from leverage selection or a smoke test.

## Recovery and scheduling

- Durable SUBMITTING precedes one possible entry POST. Unknown/NOT_FOUND after
  an attempt stays occupied; it is never retried or cleared by timeout.
- Original full plan and actual submit time persist for recovery after expiry.
- Exact terminal zero-fill releases its slot. Positive full/partial fill must
  match current signed position before canonical registration/protection.
- Canonical append gap uses bounded512KiB tail; partial/conflicting tail is an
  explicit error, not a second intent. Unsafe fill/protection failures request
  exact-owned reduceOnly closure with a durable single exit claim.
- Unknown/unprotected outcomes pause NEW entries while recovery continues.
  Network/exception errors are sanitized, visible, retried as reads, not writes.
- Verified flatness plus exact filled exit releases capacity. V3 omits inactive
  positions, so V2 verifies actual zero; missing/timeout is never invented zero.
- Each lifecycle stage retains the existing shared lock, with timeout-aware
  5m-close corridor. Fresh entries precede indexed recovery; one recovery slot
  per cycle, no full history replay. Existing resting exchange SL/TP stay active
  during scheduling pauses; profit-lock cadence can pause near the entry corridor.
- Singleton child starts from existing manager; no separate App/restart namespace.

## Actual Demo evidence

Synthetic engineering-only BTC test00:40local, not a natural strategy decision:
0.0011 @85938.70=94.53257USDT,20x; strategy-test originalSL85079.30,
TP87657.50, both exact Algo orders verified. Entry28618154844; controlled
reduceOnly exit28618154912 FILLED. Flat0.0000, protective legs absent, SQLite
CLOSED, exactly one canonical DuckDB record. Net-0.06979838USDT including fee:
this is NOT evidence of a losing/winning alpha. Cohort successor_v2_demo_smoke
is separate from natural cpc_successor_v1; no historical natural plan retimed.

67 tests passed in actual Linux image:process races, crash/lost ACK, partial/
zero fill, no resubmit, stale/expired rejection, flat V3/V2 fallback, protection
failure/exit claim, Demo allowlist, canonical cohort preservation, UI boundaries.
Windows lacks DuckDB; dependency-specific tests skip there, not in live image.

Proofs:research_lab/reports/successor_demo_roundtrip_v2_live.json,
successor_demo_activation_v2_live.json. ACTIVE_DEMO enabled00:53local after DB
closure proof. Only UI container restarted. Other owners, source/protection/
profit-lock/lifecycle/global settings hashes unchanged. Consumer child refreshed
once while disabled/flat. Earlier GRIFFAIN context warning recovered; latest
00:57local source is HEALTHY_SOURCE with no health reasons.

## Rollback

Backups:backups/successor_dispatch_v2_20261004T213122Z and
backups/successor_activation_v2_20261004T214833Z (before.tar + hashes).

First disable ONLY successor_demo_activation_v2.json orders_enabled and set mode
ENTRY_DISABLED atomically. Confirm UI/status shows entry disabled; retain
consumer recovery, SQLite, canonical intents, lifecycle and protections until
the account is demonstrably flat and outcomes are reconciled. Never restore an
old account snapshot/ledger or clear unknown holds; never reactivate CPC V7.
After exact hash/flatness checks, restore only affected code from named backups;
restore UI separately and restart ONLY its container if needed. Restoring old
manager removes this child startup hook; stop ONLY the successor child once flat.
No broad App recreation, mainnet, source/Collector rollback or history deletion.

NEXT:first NATURAL full-plan dispatch/fill/protection/closure observation, then
economic sample. Existing32 universe remains; no511 coverage claim or profit promise.
