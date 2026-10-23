# STRK queued stop review and 05:22 UTC heartbeat

No new closes since the05:17 repair checkpoint. Actual manager PID1375297,
epoch1792386988798, ACTIVE_DEMO/ordersON, status963ms old. Canonical951/951parity
alltrue;75closed/3filled/8expired/1zerofill/1resetUNKNOWN retained. Recorder52,652
written,31watched,queue0/currenterrorNULL/no newwritererrors/drops,quota.7934%.
Priorquotaerror/recovery/unknowncoverageinterval remain present after recovery.
No production/config/order/restart/entry/threshold change or new exchange request.

## Queued source review, NOT a new close or another prior STRK

The05:11 pre-repair capture retained STRKcandidate
16ddfcb65b510b6893d36ae48c19a32d1f48b7fdbc1192d89030becac5411514.
Its cash was already checked during recorder repair; only original source/path
review was pending. ALT winner+.91256288 in the SAME parent is retained, not
removed to create a stop-only population. Both net+.14797914 exfunding. Existing
winners/open/resetUNKNOWN and ARCincident remain in parent checkpoints/history.

Only this STRK source positively located,30,437,841bytes; Public path26,246,788
bytes, both frozen once. No previous STRK/otherstop/archive-index re-scan.
Original CLOSED_5M_BREAKOUT predicates reproduced, sourceclose1792383299999,
reference.05974/base.05988/rawSL.06015/rawTP.05892. ExistingcontextTRENDING,
directionNEUTRAL,confidence.74928; context is not an automatic directional veto.
This is the native hour-range crossing, not proof of impulse birth or edge.

Claimquoteage515ms, exchangeentryage751ms, close-to-fill7.019seconds. Actualshort
entry.0597,1662.5units. Source-to-fill displacement.09756sourceR, not a late-fill
diagnosis. Exact local HTTP POST clock is not retained; claim/fill clocks differ.

## Original protection and conserved realized cash

InitialverifiedSLalgo1000000246300143,clientv4stop_STRKUSDT_760ce071935e,
trigger.0601, qty1662.5. InitialTP1000000246300147 trigger.0590, samequantity;
TP laterCANCELED. Originalstop FINISHED -> ownedchild305756734 FILLED1662.5 at
.0601, trigger-to-child1ms. Flat/closure_ready true; no incident retained.

RawsourceSL.06015 vs exchangeinitialSL.0601 is NOT a laterprofit-lock move:
sameoriginalalgo/createclock/initialverification/clientprefix. Installed pinned
gateway ensure_protection rounds a non-grid shortstop downward (tighter), target
upward (nearer), without increasing stop risk. Observed prices are consistent
with that rounding; exact historical tickSize metadata is not independently
retained here, so do not claim a newly queried/filter-attested tick value.

Rawinitialrisk.748125, protectionrounding reduces reference loss by.083125:
-.748125+.083125=-.665gross; actualfill-vs-issuedtriggerdiff0; fees.09958374,
net-.76458374 excludingfunding. Not a missingstop, overshoot or observedexecution
delay. Trigger cash decomposition does not imply recoverable counterfactualprofit.

## Why this does not yet qualify a new exit rule

Pre-exit Public5m closes .05953/.05975/.05956; first favorable, none reenter the
frozenbase. Completeheldbars2, favorableextreme.7561sourceR, not DemoMarkticks or
executablefullquantityprices. RetainedsampledMarkpeak.4303R is incompleteMFE.
No evidence proves a reached profit-lock trigger was ignored. Source/exit
occurred DURING the known03:50–05:16UTC price-recording gap. Do not scan oldjournal
for nonexistent completecoverage or substitute PublicLast as exactDemoMark.
No unique economiccause/cure established, no threshold optimization/promotion.

## Checkpoint / reproduction

Subset data_lake/research/successor_strk_stop_20261019T0522_v1/capture.json
SHAe890b84a2ad138efb16e86f398e11f7e8ac5295e07a0dd631eb98e59a319e0c7;
original_sources/public_paths/analysis frozen beside it. Replay analysis only via
python -m tools.review_successor_strk_stop_20261019T0522; do NOT rerun --capture.

NEXT/tmp/successor_post_clock_epoch_20261017/heartbeat_20261019T0522_v1.json
SHAb48fca539f66167d262d21031bf7d8a729229ed8aa5dcbe54b57fd99e57564bf.
Cold reader requires --approved-capacity-repair. Local parentpacket
data_lake/research/successor_risk_exit_math_20261019_v1. STRK pending review now
resolved; do not replay asnew. Originalseal18–25OctUTC/report26OctUTC unchanged;
researchgoal unfinished. Two artifact regressions pass; not economic proof.
