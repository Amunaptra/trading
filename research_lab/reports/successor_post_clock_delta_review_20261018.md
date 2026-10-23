# Current-engine follow-up: two new stops with three winning controls

## Decision

The new evidence does NOT justify a stop/entry/reentry gate or show an economic
cure. Both new stops have fresh claimed quotes, recorded original SL/TP and
owned closing orders; PUBLIC prices also return inside their frozen range
before the Demo exit. Thus neither a common stale-quote error nor missing
protection explains these two losses. A winning Short also reenters the base:
closing every reentry is not a qualified root remedy.

The source still detects previous wallclock-hour crosses/same-bar reclaims;
that predicate is reproduced, but is not proof of continued directional demand.
No deployment or changed financial rule is claimed here.

## Complete new population, not selected stops

Frozen capture at2026-10-17T21:05:43UTC:16 owners since epoch1792235805417,
13closed,2FILLED,1EXPIRED_UNSENT. Baseline eight closed owners and their cash/
eligibility are unchanged. All eight NEW owners retained:5newclosed,2open and
1known-unsent expiry. Open positions are not assigned a final outcome.

| New close | Side / outcome | Gross USDT | Fees USDT | Net excluding funding |
| --- | --- | --- | --- | --- |
| DUSK | Long / TP | +1.84128000 | 0.08041789 | +1.76086211 |
| APR | Long / profit-lock | +2.34624000 | 0.09959300 | +2.24664700 |
| AGT | Short / stop | -1.59002100 | 0.09880181 | -1.68882281 |
| EPIC | Short / TP | +4.98528000 | 0.09555120 | +4.88972880 |
| US | Long / stop | -0.80915000 | 0.09944453 | -0.90859453 |

New5net+6.29982057; complete13net+5.80128293. Clean12net+3.41681014;
excluded profitable DUSK from the old cohort stays excluded,net+2.38447279.
These small changing samples are not evidence of positive long-run expectancy,
nor a causal effect estimate of the quote-clock repair. Source/runtime policies
were unchanged. Do not preserve a prior negative narrative by hiding winners.

## Two stop traces

AGT Short: closed5m first-cross20minutes after hourly context, source risk2.104%.
Claim quote age505ms, exchange entry age782ms, signalclose-to-entry6272ms.
Actual entry0.0771100 was5.19bps favorable versus original Public reference.
Originalstop0.078668; original bracket and1271quantity owned exit verified.
Sampled peak0.09156R (not full tick MFE). The only pre-exit Public close is
-0.40284sourceR, back inside the base. Exit fills improved cash by0.390197USDT
versus its owned stop trigger. A blanket worse-entry/exit story is unsupported.

US Long: closed5m first-cross50minutes after hourly context, source risk0.697%.
Claim quote age1270ms, exchange entry age1555ms, signalclose-to-entry9653ms.
Actual entry0.0061700 was3.24bps adverse versus original Public reference.
Originalstop0.006123; full16183quantity owned exit verified. Sampledpeak0.63830R,
then stop. Five pre-exit Public closes end at-0.67442sourceR, with base reentry.
Exit fills cost0.161830USDT versus quantized owned stop trigger. Fees0.09944453
increase the loss but gross is already negative; fees alone do not explain it.

Public-reference comparisons are NOT synchronized local POST slippage claims.
Public Last is NOT the Demo Mark protection trigger. No pre-exit Public close
crossed either original stop; exit-straddling extremes are censored. Do not infer
simultaneous Public stop triggers or actual Public fills.

## Winning control defeats another convenient patch

EPIC Short reproduces a first-cross25minutes after context, then TPnet+4.88972880
despite a pre-exit closed-price base reentry. DUSKfirst-cross and APRsame-bar
reclaim also win. This is not an argument to turn a new 2-versus3 diagnostic into
an entry threshold. Losing AGT and winning EPIC both received favorable Public
reference entries; fix source economics rather than widening quote TTL.

Expired AGT is a DIFFERENT candidate. Its live caller records QUOTE_EXPIRED,
NOT_CLAIMED,entry_write_attempted=false; it has no canonical closed result.
USELESS and BAT remain FILLED in the frozen ledger, without invented close PnL.
No new signed exchange snapshot was requested; this is not current exchange-flatness
or current protective-order liveness proof. Consumer capture was ACTIVE_DEMO,
orders_enabled=true,status age204ms at that observation, not a continuous uptime claim.

## Evidence and verification

Packet: `data_lake/research/successor_post_clock_delta_20261018_v1/`.
Frozen full capture SHA256:
`601c1cafc7684fef1c362fe7e02e4a1a13cec4d8bdef353aa5fa5ac7c4bc5bc5`.
All5new exact source events and post-exit archives recovered with original byte
pointers/checksums, source identity, policy/membership, price/flow replay and
overlapping price equality. Source search136236411bytes; path search138339253bytes,
only existing segmented archives. No absence inferred from positive seeks.

22local/22NAS regression tests; complete parsed cash/source/path parity; all10
exact archive pointers rechecked. Previous immutable8owner reports remain intact.
Research helper parameters generalize explicit cohort size while default8 stays
strict; no live module/source policy changed. Financial code/settings/activation/
evaluation pins unchanged. Zero exchange requests, financial/runtime/Collector
writes or service restarts. An initial staging read occurred before SCP finished;
it failed before source output, both transfer sessions completed, byte hashes
were verified and only then the evidence capture ran successfully.

Root source-economic remedy remains OPEN. This evidence narrows explanations;
it does not prove a qualified replacement or warrant a new threshold/stop patch.
