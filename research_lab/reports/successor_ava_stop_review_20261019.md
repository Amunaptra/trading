# New AVA short stop: owned execution and price-basis evidence

19 October 2026 local. Heartbeat00:13UTC, frozen capture00:13:44UTC.
Candidate bd9057088f2b565de733b0dca285b3236c8827b47cdfd70c9cd4fecdca000a68.
This is NOT the earlier AVA trade with2.90565USDT initial risk. No same-symbol
identity substitution. All60previous closed payloads skipped/retained by reference;
one NEW close, seven open, reset UNKNOWN and other states preserved.

## Proven execution, not a software-error inference from a losing price move

Native original decision is CLOSED_5M_BREAKOUT short, first cross at23:09:59.999UTC.
Original source predicates/versions/identity and source-before-order clocks
reproduce. Frozen base .3193, source reference .3168, source stop .3207,
source fixed target .3090. Context TRENDING/NEUTRAL;1hDMI-.16260,
4hDMI+.44945, confidence.31377. Context is not a directional veto under the
current contract. Native hour-range crossing is not verified impulse birth.

Entry180405334 SELL311.8units at.3166,23:10:06.650UTC, quote cash98.71588.
6.651s after source close; original quote age311ms at claim,601ms at exchange
fill, within original2s validity. Adverse entry difference vs source reference
.051282sourceR /6.313bps, not a demonstrated extreme delayed fill. Original
stop risk1.27838 below reserved1.520025, notional below100; isolated20x.

Owned SL Algo1000000246091543/clientv4stop_AVAUSDT_a3f9540d2654/.3207;
TP Algo1000000246091547/.3090. Original full-quantity reduce-only protections,
created1.322s/1.629s after entry respectively; not atomic with entry, but no
omitted or late stop shown here. Exit is original stop, not a profit-lock order.

SL terminal FINISHED, actualType MARKET, child180416563 BUY311.8units at
.31969974 average, signed exit quote99.68238. Trigger23:41:18.083UTC,
child23:41:18.099UTC:16ms timestamp difference. Local terminal observation
arrived74.667s after trigger, NOT74s execution delay. TP canceled without fill.

| Cash component | USDT |
|---|---:|
| Entry-to-owned-stop-trigger reference | -1.27838000 |
| Actual fill difference vs trigger (favorable) | +0.31188000 |
| Gross realized | -0.96650000 |
| Commission | 0.09919913 |
| Net excluding separately reconciled funding | -1.06569913 |

All signed cash/quantity/owned-child joins reproduce. Natural protected loss
retained; no relabelling/exclusion or false zero assigned to unresolved entries.
These are accounting identities, not executable no-slippage counterfactuals.

## What the NEW journal actually adds

Bounded extraction only around this new entry/stop:172positive records from4
existing segments,67,107,495bytes scanned under64MiB cap,3,316,482endpoint probe
bytes. Source archive26,954,756bytes, Public path16,495,354bytes; each below its
existing32MiB per-owner bound. No entire archive scan and no Binance request.
Exact journal paths/offsets/line hashes retained in demo_execution_windows_v1.json;
do not repeat these positive reads as new evidence next heartbeat.

The SL workingType is MARK_PRICE. Immediately before the exchange stop trigger,
one fresh-clock Demo book observation received204ms before trigger shows
bid.3193/ask.3196 with displayed ask quantity.8. A book event with EXCHANGE
timestamp exactly equal to the child fill timestamp shows ask.3197; it arrived
207ms AFTER the fill and therefore cannot be treated as available before the
execution. Both selected books pass2s event/transaction clock checks. Raw journal
rows are not attested accepted decision quotes or full-depth executions.

The cash identity .8*.3196 +311*.3197 =99.68238 exactly matches actual exit quote.
This is a CONSISTENT possible two-price allocation, NOT observed individual
trade fills or proof that these two book observations uniquely caused the fill.
It does show why filling below a Mark-triggered stop is compatible with the
recorded book and signed cash; the stop trigger price is not a guaranteed fill.

The recorded +/-5s book window has asks .3195.. .3201, below SL.3207. That is NOT
an absence proof about all exchange events. Exact trigger-resolution Mark tick
is not retained. Last sampled Mark publication23:41:15.064886 is.31945081,
roughly3s before the trigger. Thus we cannot reconstruct exact Mark calculation,
declare exchange malfunction, or claim CONTRACT_PRICE would improve outcomes.
MARK_PRICE and executable order-book prices are distinct references; do not
equate Public chart highs with this Demo stop trigger.

## Observed continuation and profit-lock context

Recorded sampled peak +.7795USDT/.609756R; not full tick MFE. Those recorded
observations remain below current first USD-net-proxy trigger1.20(+.08buffer)
and hard-R first1.2R. No missed above-threshold lock is proved; no tighter lock
is promoted from this single loss. A hidden inter-sample peak is not invented.

Public first pre-exit closed5m close.3139 was favorable to the source short;
subsequent closes.3147/.3151/.3171/.3183/.3173 show retracement but none closes
back inside base.3193 before actual Demo exit. Public fully-held-bar favorable
extreme .92308sourceR, adverse-.66667sourceR; straddling-bar extremes excluded.
These are Public last-price observations, NOT Demo Mark/fill replay. Unlike the
earlier MAGMA case, a pre-exit Public CLOSED-base reentry is not observed here.
No universal reentry exit/gate, missing-stop diagnosis or unique economic cure
follows. The source did produce initial favorable movement, then the original
Mark-based risk exit fired; economic advantage remains unqualified.

## Verification and continuation

Packet data_lake/research/successor_ava_stop_20261019_v1 contains original owner,
source/path pointers, new journal windows and independent cash/source/window
analyses.16local testsPASS including exact Mark/child clocks, cash-tamper refusal,
source/cash provenance, window identity checks and existing risk algebra tests.
Tests establish arithmetic/provenance, NOT profitability.

Actual consumer1326408/epoch1792359975687 fresh1.706s ACTIVE_DEMO/ordersON;
recorder1,299,881written,queue0/noerrors/drops,33watched. Financial/source pins and
approved evidence amendment verified, original prospective seal unchanged.
No new API, production code/config/order/restart/entry-disable/threshold change.
The24h record horizon still does not guarantee storage after2GiB quota fills.
Keep original18–25October entry window/report26October; seven open and reset
UNKNOWN prevent a final whole-cohort performance claim. Goal not complete.

Next delta boundary heartbeat_20261019T0013_v1.json SHA
66358647ba49a41654041afdd3d057cf169611d70830d2f802674d98be4d4255;
this AVA owner is now reviewed and must not be presented again as a new stop.
