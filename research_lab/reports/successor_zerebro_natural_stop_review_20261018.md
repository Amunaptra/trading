# NEW ZEREBRO stop and separate pending wallet-reset recovery

Read-only heartbeat 2026-10-18 16:00UTC. No exchange requests, production
code/config/orders/restart or entry-disable action by this review.

## Natural stop, not wallet reset

Candidate `d3eba34448b24313043fb37c29e30957e4d28cf3e4c9190ea31e6bd7f9d51c03`:
ZEREBRO long, entry366322977,4568qty at0.0217300,15:05:09.573UTC.
It closed naturally at15:30:36.086UTC, before the15:32:05.306UTC fresh UI entry
boundary and before the user's reported wallet reset. It is preserved in the
old cohort/archive and the916-row clean-display backup, not counted as new.

| Evidence | Verified value |
| --- | --- |
| Original/actual stop | 0.0211 /0.0211, Algo1000000245583126, full4568qty |
| Original/actual TP | 0.02278 /0.02278, Algo1000000245583132, full4568qty |
| Exact exit | Owned SELL reduceOnly MARKET child366338368,4568qty at0.0209500 |
| Trigger and child timestamps | Both1792337436086; same recorded millisecond |
| Local observation after trigger | 8577ms; not exchange execution latency |
| Gross /fees /net excluding funding | -3.56304000 /0.09748110 /-3.66052110 USDT |
| Directional fill cash vs stop trigger | -0.68520000 USDT adverse |
| Holding interval | 1526.513s |

TerminalAlgo full response actualPrice/actualQty/client ID match child and
original owner. Initial bracket, conserved quantity, closure readiness and
canonical cash independently verified; no recorded execution incident/audit error.
The adverse fill is real; its microstructure cause is not established from these
saved observations. Same-millisecond timestamps are not a zero physical-latency
claim. No evidence here of a late or missing protective-order submission.

## Source and price path

Exact original archived record and source predicates reproduced:
`CLOSED_5M_BREAKOUT`, source close15:04:59.999UTC, frozen upperbase0.02163,
reference0.02166. Quote age1351ms atclaim/1611ms atfill; source-close tofill9574ms.
These timings alone do not prove the entry was late or caused the loss.

Frozen regime is TRENDING /DOWN, confidence0.6707305785, 1hDMI-0.5740558.
The current contract treats this as context, not a direction veto: a short-window
upward range crossing can therefore produce a long against that direction label.
This is reproduced behavior, not a software side inversion. Earlier opposite-
context GTC stop remains a separate record, not proof that all such trades lose.

Five Public closed5m observations before exit:0.021469,0.021561,0.021227,
0.021631,0.021212. Four are back below0.02163. The first is already belowbase;
observed continuation did not hold. Four fully-held candles' favorable extreme is
only0.0642857 sourceR, but this is not full-tick/Demo MFE. None of the closed5m
prices crosses stop: that does NOT prove no intrabar DemoMark trigger. Entry/exit
straddling candle extrema are excluded. No exact tick/Mark path was newly fetched.

One exact source replay27,251,125bytes, one bounded forward replay19,233,864bytes;
both below unchanged32MiB owner caps. No whole archive/index scan or old source
replay. Ten source/path regression tests pass; independent Decimal gross agrees.
No economic edge/cure, universal cause, new exit/gate or threshold is qualified.

## Separate ZK reset state — pending human approval

Actual managerPID1264621 remains live, sameepoch1792325588578; fresh status at
16:00 shows ENTRY_PAUSED_RECOVERY_REQUIRED/ordersOFF. This pause was automatic,
not applied by this review. ZK candidate
`f4fa818f29516d651a61cd38c9a288b71f81f2fd4219a8e2c1df5af0bd0ddae1`
remains FILLED, entry247571896,6828qty; failure
VERIFY_CONSERVED_OWNED_EXITS/successor_exit_quantity_not_conserved. Existing latest
recovery reports external_close_exclusive_exit_required/UNPROVEN_NO_RELEASE.
Previous fresh complete private cache showed flat/noorders after reported reset.
No valid exit fill/cash has been proved. Preserve UNKNOWN, not a fabricated stop,
zero-PnL close or strategy loss. Foreground request for explicit reset-incident
reconciliation/re-enable approval remains unanswered; heartbeat is NOT approval.

Capture16:00:42UTC45owners=41CLOSED/1FILLED/3EXPIRED_UNSENT; exact NEWclosed1 above,
all winners/open/unknown/incidents preserved. Canonical parity and approved audit
code/financial pins verified. Prospective reader16:00:57UTC ACCRUING, ordersOFF,
fresh2965ms, original two audit-file drift flags retained. Clean display reset
does not reset these canonical records. GoalOPEN; fixed18–25October window/
26October report unchanged. Technical correctness is not profitability evidence.

Evidence packets:
`data_lake/research/successor_zerebro_stop_20261018_v1/`
and `successor_exit_full_response_20261018_v1/heartbeat_20261018T1600_v1.json`.
FullcaptureSHA `ce62551bb56c38325f58da2019cdcf59eda7a9f666feedbdca9334c86cd7aa87`;
exactsubsetSHA `02cdcd4ec8833486854ee41af34a4c7193661151c099c52bc8db9cfac22b0613`.
