# 2026-10-19 03:12 UTC bounded heartbeat: three new stops

## Population and runtime

TrueNAS .197, actual manager consumer PID1326408, epoch1792359975687,
ACTIVE_DEMO/orders_enabled=true, status age745ms. Canonical parity947/947 OK.
Reservation counts71CLOSED/3FILLED/7EXPIRED_UNSENT/1TERMINAL_ZERO_FILL/
1ACCOUNT_RESET_UNRESOLVED. Old67closed owners retained by reference, not replayed.
Four genuine new canonical closes; previous NXPC285bac42... is NOT this NXPC.
PENDLE winner, open and reset-UNKNOWN owners retained in immutable parent.

| New close | Side | Gross | Fees | Net ex funding |
|---|---|---:|---:|---:|
| PENDLE | long / profit lock | .68160000 | .07842432 | +.60317568 |
| BOME | short / stop | -.63856800 | .09960063 | -.73816863 |
| NXPC bfe1a714... | short / stop | -.80730000 | .09951525 | -.90681525 |
| ARC | long / stop, incident retained | -1.09745000 | .09885222 | -1.19630222 |

All four net -2.23811042; three-stop diagnostic subset -2.84128610 is NOT
the complete outcome population. All actual fill quantities, original brackets,
owned exit children and cash/fees verified by existing cold analyzer.

## Original source and price paths

Exact original decision records positively located for these three stops ONLY;
67,129,321 source bytes and48,913,973 Public path bytes bounded/frozen once.
No old stop/archive/index rescan. All three native source predicates reproduced:
BOME CLOSED_5M_BREAKOUT, NXPC CLOSED_5M_RETEST_RECLAIM, ARC CLOSED_5M_BREAKOUT.
These are hour-range crossings, NOT independently verified impulse births.

BOME reference .000622/base .0006226; first post-entry Public close .0006221
remained beyond the short breakout, second .0006233 reentered the base and
subsequent closes deteriorated. NXPC reference .1597/base .1601; its sole
pre-exit closed5m .1598 did NOT reenter the base. ARC stopped166.583seconds after
entry, before any later5m close. A closed-bar base-reentry exit therefore cannot
be declared a universal cure from these cases. Public Last is not Demo Mark;
entry/exit-straddling extrema excluded and no hypothetical executable PnL claimed.

Quote ages at reservation claim BOME1881/NXPC1120/ARC1181ms satisfy retained
2000ms clock. Exchange fill ages2143/1377/1414ms are different clocks. BOME's
2143ms does NOT establish a stale local POST; exact local HTTP POST clock is
not archived. Source-close-to-fill8.649/8.168/7.505seconds respectively.

## Exit and incident attribution

Original stops/children:
BOME1000000246225244/227128989, NXPC1000000246229125/171211691,
ARC1000000246249634/352347898. Trigger-to-child0/1/0ms respectively.
Reference stop cash -2.809939 + favorable fill difference .266621 - fees
.29796810 = actual three-stop net -2.84128610. This identity is not recoverable
profit or an executable counterfactual. No missing original stop proved.

ARC SL .04202, TP .044, full2335qty verified originally. Stop FINISHED,
child FILLED2335 at .04210; TP1000000246249641 CANCELED. Durable exit_progress
flat=true, closure_ready=true, remaining0, no pending child IDs.
Retained ReadTimeout stage VERIFY_OWNED_FLAT_CLEANUP is AFTER conserved owned
exit evidence/zero remaining were observed. That stage includes protection
cleanup and the subsequent authenticated flat read; exact failing endpoint is
NOT retained, so do not claim it. Dispatcher _recover and ledger
record_recovery_failure permanently flag incidents conservatively even when a
later recovery closes the owner. ARC remains evaluation_eligible=false and its
cash loss is retained. This is NOT proof timeout caused the stop or missing SL.
No production fix or reclassification authorized/applied.

## Recorder capacity and known diagnosis gap

Fresh captured recorder writer_alive=true, currenterrorNULL, queue0,
written3,054,779; writer_errors4 versus previous3. Actual past error cause remains
UNKNOWN; previously reproduced loss of last-error history is still pending human
approval. No synthetic fixture error is attributed to production.

03:16UTC metadata-only journal measurement:118files,1,938,556,969bytes of
2,147,483,648 cap (90.27%). Filesystem is not the2GiB recording quota. At cap,
recording degrades/halts by design, trading does not intentionally stop. No auto
deletion, quota increase, storage-policy change or restart applied. Capacity
decision requires separate user approval; no full-period coverage claim.

## Reproduction / next checkpoint

Parent data_lake/research/successor_risk_exit_math_20261019_v1/
heartbeat_20261019T0312_v1.json SHA256
bbc119ddb2c2dd9b5eef5e9cfcc1107902f4a810d673e26900513f56a8986657.
NAS same basename under/tmp/successor_post_clock_epoch_20261017.
Subset data_lake/research/successor_three_stops_20261019T0312_v1;
capture SHA e5e32dea5b02058d0598ccad3a938d667408f8fc9ae6dd1c3d519fdadc91911b.
tools/review_successor_three_stops_20261019T0312.py reuses unchanged bounded
locators and analyzers; do NOT rerun --capture once artifacts exist.

No Binance requests, production code/config/order changes, restart, threshold
search or new gate. Original seal/prospective window unchanged. Findings are
descriptive; economic cause/cure and goal completion NOT established.
