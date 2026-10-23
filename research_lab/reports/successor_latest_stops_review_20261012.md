# Current closures and exact new stop audit — 2026-10-12

## Frozen source of truth, not a continuously refreshed total

Canonical updated01:00:59 UTC; snapshot01:01:12 UTC. Eligible successor closures
212, net-40.59363342 USDT. Separate486-row all-engine ledger is NOT this cohort.
Allprevious204 and subsequent RVN/AERO two closures remain unchanged. Since the
previous206 snapshot there are six new closures, net+5.98935552:

| Symbol | Side | Outcome | Net USDT |
|---|---|---|---:|
| CKB |short|profit_lock|+1.35322158|
| MAGIC |short|profit_lock|+2.05063281|
| ORCA |short|tp1|+0.97997280|
| S |short|stop|-2.23775600|
| CKB |long|tp1|+4.94521904|
| APT |long|stop|-1.10193471|

Four new winners are retained; do not say all short selections or all recent
trades lose. Overall cohort remains negative. This recent positive delta is not
a proved economic recovery. Source policy291652...65f and nativec9 unchanged.

## Two exact authenticated Demo stop checks

Read exact stored entry/exit order IDs, corresponding executions and stop Algo
IDs. Order/client/symbol/side identity, complete quantity, realized profit,
USDT commission and canonical net match. Both stop Algos identify the actual
filled reduce-only exit child. Full independent LOCAL replay from retained
response evidence reproduces all fields exactly; no network in that replay.

| Case | Initial raw stop risk USDT | Entry adverse displacement / planned risk | Exit adverse displacement / raw risk | Stop created after entry fill | Entry-to-exit |
|---|---:|---:|---:|---:|---:|
| S short |2.4753600|+0.102041R|-0.135802R|2.637s|20.945min|
| APT long |1.0170800|-0.103787R|+0.005532R|1.901s|13.414min|

Negative displacement means a BETTER price. APT entered better than source VWAP
yet stopped: universal entry-slippage explanation is again unsupported. These
are raw-plan risk denominators, not rounded-trigger risk. Entry fill-to-create
measures exchange timestamps, not an atomic entry bracket or protection verified
at every instant. Both stop closures happened many minutes after creation;
this audit does not establish a missing initial stop or manual closure cause.

S raw stop0.06542 versus submitted/queried trigger0.0654000. The initial auditor
incorrectly required exact equality to the raw plan and reported a discrepancy.
The gateway explicitly rounds a short stop closer to entry on the Demo grid.
V2 compares actual queried trigger with the exact submitted owned Algo record;
they agree. V1 retained and superseded; no live fix from this diagnostic false
positive. Historical tick-size ancestry is not independently reconstructed.
APT raw/submitted stop0.9107 agrees; exact exit average0.910648.

The payload still contains legacy status RESERVED, while authoritative SQLite
column state is CLOSED for both. This is metadata from reservation creation,
not evidence of an unreleased live position/capacity fault. Do not infer account
inventory from that payload field. Consumer snapshot ACTIVE_DEMO/orders true,
but current authenticated account/protection inventory was not polled.

Signal-plan copy identity was also checked: saved and intent plan hashes/reference
prices agree. APT reference0.9211885772616418 is entry VWAP from source market
geometry (signal_plan_v2), not a changed candle close manufactured by V4. Stop
and target remain fixed signal prices. Do not label VWAP-versus-fill difference
as an undocumented executor-created strategy.

## Operational safety and evidence

Binance skill authentication/security and Futures endpoint references read;
NAS has no binance-cli. Existing pooled Demo transport reused INSIDE the current
V4 container for GET only. Mainnet and every POST/DELETE are forbidden by the
auditor wrapper. No credential/profile transfer, installation or service restart.
V1=10signed Demo GETs; V2=10 more after correcting raw/normalized-price check;
WHOLE TURN20signed GETs, zero exchange/runtime/financial writes. No generic
account polling, subscriptions or archive reindexing. Five tests PASS Windows/NAS.
Old capture helper now requires a new explicit cold output to prevent collisions;
this research-tool change is NOT deployed in execution.

SHA pins: delta14049457...988c; V2exchangefa4804c0...23ce;
independent verified report0ba22688...1796. Immutable cold packet retains originals,
current evidence, tests and source references. Ops sections backed up/merged only.

## Remaining root work

These two new stops do not demonstrate a new order/protection ownership defect.
That is narrower than declaring the whole212-trade system correct or identifying
the market cause of these entries. Source economics remain OPEN. Next reconstruct
their exact frozen pattern and pre-entry context alongside allfour NEW winners
using committed source records. Reuse the prior verified prefix and decode the
new tail; do not rescan the whole historical archive or add a fitted gate.
Existing single-day tail reader must explicitly support the observed midnight
rollover before use; never silently truncate history at a partition boundary.
