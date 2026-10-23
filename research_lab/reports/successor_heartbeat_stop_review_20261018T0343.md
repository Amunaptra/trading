# New stop review — 2026-10-18 03:43 UTC

Only closes after reviewed `heartbeat_20261018T0245_v1.json` were analysed.
TrueNAS197, read-only reservation/attempt ledgers and canonical DB read model;
no Binance request or production code/config/order/restart change.

## New findings

Two new SHORT stops, total gross -3.63765000, fees .17796139,
net **-3.81561139 USDT excluding funding**:

| Symbol | Qty | Entry order | Owned stop / TP | Exit order / price | Net |
|---|---:|---|---|---|---:|
| DUSK | 781 | 299874758 | .12794 / .12278 | 299901319 / .12765 | -1.28492339 |
| ICNT | 640 | 218127837 | .1562 / .1454 | 218134364 / .1561 | -2.53068800 |

DUSK closed03:24:48.089UTC, ICNT02:51:32.097UTC. Both exact closing client IDs
match original `v4stop_<symbol>_<plan-prefix>` identities; full algo IDs retained
in the immutable capture. Opposite-side reduceOnly filled quantity equals original
entry quantity, signed quote cash reconciles gross, gross-fees equals net.
DUSK entry uses actual cumQuote/781, not rounded avgPrice, for cash arithmetic.

Original archived source decisions replayed exactly for BOTH: first closed-5m
cross of previous-hour range, not retest/reclaim. Prior context age10/35minutes.
Original stop and 2R source-target geometry, source evidence/version and source
before order clocks all match. Positive byte-locator reads total54,441,209bytes
for these two source IDs only; no full archive/index scan or absence claim.

Quote age at claim904/1814ms, within original2000ms. Exchange entry age1178/2081ms
is not a local POST timestamp; ICNT2081ms does NOT prove a pre-POST expiry bypass.
Signal close to exchange fill12.981/11.824seconds. Actual fills were17.41/19.66bps
adverse versus Public signal close, but those figures mix Public/Demo price
basis and elapsed market movement: not an isolated execution-slippage measure.
No source-query or reconstructed Public/Mark path was requested.

Both exits are BETTER than owned stop triggers: +.22649/+.064USDT relative cash,
so adverse stop-fill slippage does not explain these losses. Sampled peak R
.7113/-.1026 is not complete tick MFE. Correct predicates/brackets do not prove
economic edge. No new common software defect or unique economic root cause is
established, and no regime/side/threshold patch is justified by these two stops.

## State and boundaries

Capture03:43:16UTC:27owners=24CLOSED/1FILLED(DOGE)/2EXPIRED_UNSENT; no missing
canonical row, parityOK, source/financial pins unchanged. Actual consumer module
verified inside managerPID1099594, sameepoch1792235805417, ACTIVE_DEMO,
orders_enabled=true, capture180ms old. All wins/exclusions/open/expired retained.

Sealed-window reader03:44:06UTC:phaseACCRUING, age752ms, policy drift empty.
Seven actual entries in the window, all seven now closed:5SL/2PL, recorded net
subtotal -5.40097063USDT excludingfunding. This is NOT the completed Oct18–25
cohort, final funding or economic verdict. Existing DOGE entry is pre-window,
not silently inserted. Full source opportunity coverage remains UNKNOWN.
Report dateOct26UTC unchanged. GoalOPEN; local-only lifecycle fix NOT deployed.

Evidence packet: data_lake/research/successor_post_clock_delta_20261018_v1/
heartbeat_20261018T0343_v1.json, SHA256
d083490643df13d4b4543f3c9430037bf898d3846fe847fec4d9f12c5fd9b536.
Analysis: heartbeat_analysis_20261018T0343_v1.json and
heartbeat_source_analysis_20261018T0343_v1.json. Original positive pointers:
heartbeat_sources_20261018T0343_v1.json. Forward accounting preserved separately
in successor_prospective_evidence_20261018_v1/heartbeat_20261018T0343_v1.json.
