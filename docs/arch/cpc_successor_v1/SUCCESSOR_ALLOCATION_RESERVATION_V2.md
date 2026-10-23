# Successor V2: allocation and durable capacity core

State: ALLOCATION_AND_RESERVATION_CORE_INSTALLED_DISPATCH_NOT_ACTIVE.
Operator limits remain 10 account positions including pending, 100 USDT total
notional ceiling, 5–20x isolated, Demo only. No global V4 settings changes.
This phase implements the next allocation/reservation prerequisites, NOT an
activated order route. Do not describe this as a completed Demo entry test.

## Flow and ownership

Full immutable signal (original closed 5m + 15s deadline)
-> explicit selected notional + fresh Demo facts + original strategy stop/target
-> successor_allocation_v2 (pure leverage, size and IOC draft preparation)
-> successor_reservations_v2 (SQLite transactional capacity and collateral)
-> NEXT existing V4 write-lock dispatcher / exact client-ID recovery
-> NEXT actual verified fill registration / immediate SL-TP / lifecycle / closure.

Signal layer alone owns stop/target. Allocation never moves them, never invents
a fixed 1.5 USDT risk, and never multiplies 100 USDT by leverage. Requested
notional is mandatory caller input, not automatically 100 from a measurement.
Transport basis/spread/band, cost allowance and liquidation headroom are explicit
caller inputs; test fixtures (including 1R headroom/0.2 USDT costs) are NOT a
promoted live policy. This is not another strategy threshold optimization.

## Leverage and rounding

Read current authenticated per-symbol Demo brackets. For 20 down to 5, bounded
by the entry bracket's initialLeverage, estimate isolated liquidation with fees
deducted from collateral. Solve equity=maintenance at each tier and require that
the calculated liquidation notional falls in that same tier. Require caller-
declared stop/liquidation headroom and available collateral. No fake fixed MMR.
Recompute after quantity step rounding; fail explicitly if no feasible leverage.
The estimate is not verified exchange liquidation and never guarantees stop loss.

Short sell IOC only bounds the adverse lower price, not a favourable higher fill.
Size is reduced BEFORE draft checks using the original stop as highest acceptable
geometry price. Thus fills WITHIN the fixed geometry stay <=100 USDT; an outside-
geometry fill is not safe just because price improved. Future actual dispatcher
must validate fill notional and geometry, and handle any unexpected exposure.
That fail-safe recovery remains unimplemented here; no live orders are enabled.

Binance primary references checked:
- https://developers.binance.com/docs/derivatives/usds-margined-futures/account/rest-api/Notional-and-Leverage-Brackets
- https://www.binance.com/en-IN/support/faq/detail/b3c689c1f50a44cabb3a84e663b81d93

## Reservation durability and failure rules

Separate small local SQLite OLTP ledger, not the DuckDB closed-trade read model
and not a growing historical JSONL on the hot path. BEGIN IMMEDIATE + synchronous
FULL + DELETE journal, primary-key candidate lookup and active-state index.
Same engine/symbol/side/original-close candidate is a permanent tombstone: restart
cannot renew TTL or obtain a new order identity. History is SQL-indexed, not scanned.

Account facts require complete authenticated one-way, single-asset USDT reads:
positions, regular non-reduce entry orders, available balance, each request-start
timestamp AFTER original plan preparation and BEFORE reservation; reservation
also requires original close+15s TTL still valid. Do not apply quote's separate
2s maximum age to account GET latency. Count occupied symbols and reservations;
protection orders do not consume another slot. Reject duplicate-symbol entry.
Holds also reserve collateral atomically (conservatively double-holding if already
reflected by exchange availableBalance, until reconciliation is implemented).

RESERVED never-attempted rows can expire locally. SUBMITTING is committed before
transport, is sticky after process crash or TTL, and cannot obtain another first
attempt. Only exact terminal zero-fill exchange lookup releases such a hold.
Positive fill/unknown/closure reconciliation remains NEXT; uncertain records must
not be cleared by reboot, timeout, NOT_FOUND alone, or an operator UI refresh.

SQLite alone cannot constrain manual exchange orders or unrelated legacy writers.
The future sole entry consumer must use the existing V4 manager/container write
lock and refresh capacity immediately before submit. No new daemon or private lock
namespace was installed; current source authority stays NONE/orders=false.

## Verification / deploy / rollback

39 tests: 21 new allocation/reservation/read-boundary +18 prior limits/binding/verified-fill.
Includes independent-process 10-slot race, duplicate candidate race, abrupt crash
after durable claim, collateral double-spend, Long/Short, tier recalculation,
5–20 bounds, zero-fill-only release, stale/invalid facts and fixed geometry.
All test DBs are disposable; no live-account reservation created.
Reserved binding also roundtrips to verified-fill ownership for both sides in
fixtures. Read probe explicitly tests rejection of POST/DELETE/mainnet/unsigned.

Deploy only new inactive helpers/tests/probe and docs, after remote timestamp
backup. Existing source/risk/binding/manager/lifecycle/Collector boundaries hashed;
owners must retain start/restart/OOM state. Guarded deploy script:
tools/deploy_successor_allocation_v2.py. Backup and live result recorded in
research_lab/reports/successor_allocation_v2_live.json.
Actual backup: /mnt/SlotEng/Project/trading/backups/successor_allocation_v2_20261004T210110Z/.
Initial install verified 36 Linux tests at 00:01:39 local. Source was DEGRADED
with GRIFFAIN hourly context warming; protected owners and 35 boundaries unchanged.
That source limitation predates these inactive helpers and is not a claimed fix.
Final expanded suite has 39 tests; require latest live proof, not this first run.
00:09:07 local Linux39 PASS, Windows39 PASS;9owners/35sealed unchanged.
At this check source still DEGRADED (hourly context availability); no source
threshold, capture/retry behaviour or membership changed by this phase.

One-shot tools/probe_successor_demo_capacity_v2.py uses existing V4 client only
with authenticated GET allowlist, Demo host pinning, one read attempt, sanitized
output. Five reads in parallel, no POST/DELETE, no credential logging or settings
changes. Proof: successor_demo_capacity_v2_readonly.json. No polling service added.
First real run: all five HTTP200, 4.73s request-start age. The initial inactive
prototype wrongly applied the quote2s rule to account GETs. Corrected BEFORE
activation: capacity reads start within original signal window; actual quote
age rule2s and original15s expiry remain unchanged. Added4.7s account-read test,
with fresh quote, and expiry rejection. No timestamp reset or reservation.
First failure proof preserved in phase backup. Probe reads alone are explicitly
NOT entry permission and do not claim eligibility for a real candidate.
Final RO check00:09:13local: fiveHTTP200,5.20s request-start age, exchange0open
positions/0regular orders,ONE_WAY,4908.98454345USDT available; BTC10tiers parsed
(tier1 MMR0.004/max125x; operator selector remains5–20 only). This is a timestamped
account observation, not a current perpetual balance claim or real leverage/fill
test. Dispatcher transport must fit original15s deadline, not renew it to hide
5s API latency. No real reservation or protection test claimed here.

Rollback: leave inactive helpers for audit, or move ONLY the six phase files to
a new timestamp archive after hash preflight; restore only phase docs from exact
docs-before.tar if their installed hashes still match. No manager restart, no
V4 settings restore, no reservation/history deletion. Actual dispatch remains NEXT.
