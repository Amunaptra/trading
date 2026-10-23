# Fresh six trade-window public path: adverse source moves, exact trigger still unknown

Reused frozen six-context journal proof88683800...5872e, SAMEcaptured head9b756ed2.
No new head/network/collection. Rehashed17already-certified spans,1.0377GB;
only4115matching records decoded, no global chain reindex. Allsix public grids
complete, zero OHLC conflict, every receipt variant retained for local replay.

## Source direction versus Demo bookkeeping

Prices are PUBLIC LAST, not Demo MARK, contract quotes, fills or executable depth.
Trade clocks are saved verified entry-order update and final saved exit update.
The last completed public close strictly inside each real trade window, relative
to actual entry/raw original stop risk, is:

| Case | Actual outcome | Last public close inside trade /R | Initial public TP seen in any overlap block? |
|---|---|---:|---|
| ERA long | stop | -.681818 | no |
| LSK long | stop | -.735294 | no |
| TIA long | stop | -.901639 | no |
| CKB short | profitlock | +1.572034 | no |
| PLUME short | profitlock | +.679245 | no |
| BAT short | profitlock | +.174129 | no |

Allthree longs have adverse public price points BEFORE actual Demo closure.
Thus their losses are not explained solely as profitable public paths spoiled
by Demo execution. This does NOT identify unique causal source failure, guarantee
the same live fill or exclude Demo-basis/slippage contribution. Public original
target not reached even in the larger overlapping-block envelope in any of six.
No hypothetical change to TP/profitlock is qualified by that observation.

## Critical uncertainty not flattened

Allthree stop cases have PUBLIC SL inside overlapping5m envelope but NONE has
SL in a wholly contained bar or at a close point inside the real trade window.
Touch is in a PARTIAL entry/exit-overlap block; OHLC can include before-entry or
after-exit prices. ERA3fullycontainedbars, LSK0, TIA29. Do NOT report 'public
SL before Demo exit verified', public-first-touch equivalence, or Demo fault.
LSK's short7minute lifespan especially makes whole-contained bars inadequate;
its single inside-window close still documents negative price displacement.

CKB's last public point+1.572R versus saved gross exit+.847R is NOT an execution
loss estimate: clocks, MARK/contract/public bases and protection lifecycle differ.
Next matched Demo MARK/owned-stop observation is needed to resolve trigger
timing and that contribution. Preserve original cohorts; no exit/side/age gate.
Root economic remedy remains OPEN; existing rule behavior unchanged.

## Implementation verification

FirstV1 had a canonical candidate-key mismatch; six UNKNOWN rows were ENGINEERING
errors, not six market-data failures. Preserved. V2 fixes identity key and makes
unexpected KeyError fatal. V3 adds original bar variants for full local replay;
same V2 economic measurements, no changed signal/financial rule.
Five tests PASS Windows/NAS: partial-block bounds, real close point, missing/
conflicting data, side mirror/schema failure, certified-span alteration/overlap.
Full saved-public-bar measurement replay ALLsix local PASS; NOT raw-journal or
Demo-MARK-independent replay. Result7c65ce4e02a304c6079ed952a4574487f48225acb83cd726a3042e174df1fed6.
Local proof retained separately; source-code hash and raw bar provenance included.

Zero API/financial writes, no Collector/V4/config/runtime/services/source edits.
Cold fresh_public_path_pack_v1, backed-up first-section operations merge only.
No current exchange inventory or current protection verification claimed.
