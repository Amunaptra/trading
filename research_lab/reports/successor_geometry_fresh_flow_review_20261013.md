# Original geometry versus actual fresh participation — 2026-10-13 local

## What changed in the evidence

The positive120m final-close association is NOT equivalent to completing a2R
trade. ALL2286 original native geometry paths were reproduced from the existing
1.1MB OHLC cache and joined to the frozen hourly-flow/OI states. No4.7GB reindex.
Original identities, versions, reference, stop, target and ambiguity were retained.

Necessary **optimistic proxy**: exact original trigger-price exit,0spread/slippage/
funding, assumed5bp commission per leg (NOT verified account fee). Full120m
no-touch paths are separately marked at the final close, NOT the live24h exit
rule.111unresolved paths have NO imputed payoff.2175known proxy values evaluated.
These are neither actual Demo fills nor executable portfolios.

## Preserve both the counterexample and the limitations

Short contraction/aligned pressure:

| Scope | All | Target / stop | No touch | Ambiguous/censored | Known proxy net mean |
|---|---:|---:|---:|---:|---|
| structural selected |72|18 /34|14|6|-.10372R; +.16525% reference notional|
| market passed |53|12 /29|10|2|-.05804R; +.15429% reference notional|

For the41resolved MARKET-PASSED paths, original gross boundary sum is-5R BEFORE
fees; fee-proxy sum-9.28490R. This subset's weak TP/SL result is therefore not
solely commission, nor just non-executable structural candidates. The other12
paths remain in the denominator; this resolved sum is NOT overall expectancy.

Important:variable stop widths mean a mean return per reference notional can be
positive while mean R is negative. Do NOT turn negative R alone into a claim
that equal-notional cash would lose. Conversely do not label positive notional
mean a robust strategy: here market-passed median is-.68483%,21of51known proxy
values positive,2ambiguous paths, no actual fills/dynamic exits/portfolio proof.

Long structural contraction/aligned has24targets/24stops/10no-touch/3ambiguous,
known proxy+.29805R and+.11451% mean. MARKET-PASSED same label has11targets/
15stops/8no-touch, known proxy+.19935R but-.001092% reference-notional mean.
Do not pool source/market populations, erase positive long counterexamples,
or pick a favorable average to qualify a source. Full groups/days retained in JSON.

## Current cash snapshot and actual new5m evidence

Captured21:43:28UTC onOct12 (00:43localOct13):272clean closures net-36.40426725.
Baseline204net-48.09773806 unchanged;68after204+11.69347081.549all-history records
have fullJSON/DuckDB parity, NOT the clean272population. Consumer ACTIVE_DEMO,
0filled reservations in this snapshot; no current exchange-flat/protection audit.
Full68cash/owner/source/risk replay matches Windows and NAS exactly.

Ten actual entries AFTER the new closed-flow capture began, allmatched by
symbol/close/source_evidence_id/membership/entry-policy/originalSLTP and causal
evidence timestamps before the actual entry fill. Outcomes7stop/1profit-lock/
2TP, actual net-2.38104099. Other2new closures had entered before capture and
were not smuggled into this10-entry cohort.

An anchored forward read from the prior18:31durable head to a fresh head scanned
281,363,731bytes/42,489records, not prior history. Each link/hash and terminal head
verified; genesis NOT verified. Kept30actual pre-entry5m flow bars, all pressure
arithmetic/source clocks/cash identities replayed locally. This is a small
closed-cohort study, NOT a full prospective tradeable-universe test.

Last5m pressure is aligned in **9/10**, opposed in PLUME long. Seven stops include
6aligned and1opposed. Thus an alignment-only gate might flag PLUME, but cannot
eliminate this loss series. RVN short stopped with relative signed quote pressure
+.44419; GTC short TP with+.01081. These are signed quote-delta/total relative
to trade side, NOT percentages of sell volume. Rolling3bars likewise does not
cleanly separate winners: S long profit-lock has opposed3barpressure.

Native source c9 remains unchanged and does not consume this ancillary flow.
The capture change did not purport to fix economic logic. No new threshold,
direction/route ban, execution or protection edit is warranted by these10cases.

## Verification and source-level next requirement

6geometry tests PASS Windows/NAS; ALL2286paths/payoffs/groups/market splits/dates/
pins parsed-exact across platforms.2175known fee-arithmetic values independently
checked from saved schema. ALL10actual closure/cash/pressure timestamps and raw
measurements match. No money/price tolerance used. Platform JSON byte hashes
differ by newline representation and are recorded separately, not conflated.
Not independent full raw-journal replay. All earlier partial variants retained.

The source must be evaluated on the **path to stop versus target, costs, risk
and holding horizon**, not just price crossed a level, contemporaneous volume
direction or positive final return. A proposed continuation forecast must use
pre-entry state and unseen outcomes; original geometry/unknowns/selection must
remain explicit. Do not retune rejected early/wide-stop/uncapped/flow-ridge
prototypes, or install another gate from these descriptive partitions.
Economic root cure remains OPEN; no replacement source qualified in this packet.

Cold geometry_fresh_flow_pack_v1 only. Native/financial configs/Collector/V4/
services unchanged this turn. Ops documents merged with timestamp backup;
rollback is document-only, retain evidence. Prior live observation deployment
and its rollback remain as documented in flow_owner_live_pack_v2.
