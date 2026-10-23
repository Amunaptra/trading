# New closure review — 2026-10-18 02:47 UTC

Read-only review on TrueNAS 192.168.100.197. Previous reviewed boundary:
`followup_20261018_v3.json` (Oct17 21:40:43 UTC). No old closure was reanalysed.

## Result

Seven NEW closes: five original-stop exits and two profit-lock exits.
Gross -3.35223200, commissions 0.49617621, net **-3.84840821 USDT excluding funding**.
All winning, excluded, expired and open records remain in the complete capture.

| Symbol / side | Exit | Net USDT | Quote age at claim, ms | Original source route |
|---|---|---:|---:|---|
| AGT long | SL | -1.45143665 | 654 | First closed-5m cross |
| FET long | SL | -0.81161232 | 581 | First closed-5m cross |
| TIA long | SL | -0.86396040 | 1106 | First closed-5m cross |
| ZEC long | PL | +0.04020171 | 1065 | Closed-5m retest/reclaim |
| ZEREBRO long | SL | -0.53863564 | 879 | Closed-5m retest/reclaim |
| US short | PL | +0.74736753 | 751 | First closed-5m cross |
| APR short | SL | -0.97033244 | 1872 | First closed-5m cross |

All seven exact original archived source decisions were located and replayed;
native predicates, source-before-order clocks, SL/TP geometry and identities match.
Only positive byte-location searches for these seven decisions were performed
(168,120,897 bytes total), not a full archive/index scan. No absence inferred.
Both winners were retained as controls; no side/route/threshold selection follows.

All seven entry cash identities, closing quantities, opposite-side reduceOnly owned
exit identities, recorded initial SL/TP and actual gross-minus-fees reconcile.
Five stop entry fills were 6.975–11.088 seconds after signal close. Their quote
ages at reservation claim were within the original 2000ms lifetime. APR exchange
entry clock is 2114ms after its quote, but that is NOT the local pre-POST clock
and does not establish a deadline violation. Local POST timing remains unarchived.

Stop exit cash differences versus owned trigger: AGT +0.106656, FET 0,
TIA -0.030600, ZEREBRO -0.005950, APR 0 USDT. There is no common adverse stop
slippage, missing protection or stale-claim explanation for this loss group.
Recorded sampled peak R: AGT .6152, FET .1519, TIA -.0952, ZEREBRO .2405,
APR -.0309; these are not complete tick MFE. Price loss itself is not a software bug.
Economic cause/remedy remains unresolved; no new market-path/API request made.

Full IDs, original/actual triggers, executed quantities and signed cash remain in
`data_lake/research/successor_post_clock_delta_20261018_v1/heartbeat_20261018T0245_v1.json`.
Verified computations: `heartbeat_20261018T0245_analysis_v1.json` and
`heartbeat_source_analysis_20261018T0245_v1.json`; original source pointers:
`heartbeat_sources_2026-10-17.json`, `heartbeat_sources_2026-10-18.json`.

## Operational and sealed-window status

Actual consumer module verified inside manager at PID1099594; same epoch
1792235805417, ACTIVE_DEMO, orders_enabled=true. Fresh reader snapshot age216ms.
Capture: 27 owners =22CLOSED /3FILLED /2EXPIRED_UNSENT; canonical parity OK,
no missing canonical closure. Financial/source pins unchanged.

Sealed forward window has STARTED and is ACCRUING, not complete: seven actual
entries in the window, five cash-reconciled closes and two open/unresolved entries.
Realized CLOSED subtotal -1.58535924 excluding funding; NOT whole-cohort final PnL.
Two of the seven newly reviewed closes belong to pre-window entries and are not
silently inserted into this forward entry cohort. Policy drift empty; source
opportunity coverage UNKNOWN. Report date remains Oct26 UTC. No success/GO claim.

No Binance requests, runtime/config/order edits, restarts, new timers, entry
disable or threshold tuning. Existing local-only lifecycle projection patch is
NOT deployed and is not a claimed economic repair. Heartbeat authorization is
read-only; any production correction requires a separate human decision.
