# ADR-CPC-LONG-MATURE-IMPULSE-003

Status: approved for Binance Futures Demo CPC only  
Date: 2026-09-23  
Authority: operator request to correct late Long entries while preserving proven winners

## Problem

The CPC selector ranks relative momentum, taker flow, participation and OI. Its
`EARLY_CONTINUATION` route bounded only movement after the closed 1h decision.
It did not distinguish an early impulse from a 1h decision that was already
overbought, extended and losing acceleration. Long directional alignment was
also intentionally a no-op while the earlier Short defect was corrected.

The observed symptom was eleven Long stops beginning with BLESSUSDT after a
previously profitable Long sequence. This was not order latency: nine of the
ten 2026-09-22 closes entered roughly two to four minutes after the hour.

## Evidence

Read-only reconstruction used the canonical closed-trade report and exact
Binance USD-M public closed 1h bars at each decision cutoff. The eleven prior
winning Longs had mean 4h/12h returns of 4.69%/7.04% and mean momentum
acceleration `+0.0213`. The eleven-stop group had 8.50%/11.93% and acceleration
`-0.00275`; median RSI moved from 71.53 to 85.05.

Across 38 natural post-policy Longs, the bounded conjunction below flagged
seven losses, zero wins and `-10.33862911 USDT` of observed net outcome:

```
RSI14 >= 80
AND EMA20 distance >= 2.4 ATR
AND (1h momentum acceleration <= 0.02 OR up-trend age >= 8 closes)
```

Public 5m structural replay is approximate, not fill proof. Of those seven
flagged losses, two invalidated before a valid retest/resume, three remained
unconfirmed, and two later reached structural readiness. Therefore the change
must be a route demotion, not a claim that all seven losses disappear.

## Decision

Add causal RSI14, seeded EMA20/ATR extension, 1h-vs-prior-three acceleration,
directional trend age and decision-candle close location to the existing
immutable CPC feature snapshot. These are additive evidence fields and do not
change ranking or candidate allocation.

When the conjunction above is true for a Long candidate, suppress only
`EARLY_CONTINUATION` and return `RETEST_RESUME/WATCHING_RETEST` with reason
`long_mature_impulse_requires_retest`. Existing closed-5m retest, later resume,
0.25R resume-chase, original 1R invalidation, portfolio risk, IOC execution,
stop, target and profit-lock contracts remain unchanged.

## Failure behavior

With the guard enabled, missing or malformed required features make the entry
quality evaluation `UNAVAILABLE`; they are never normalized to zero. Short
behavior is unchanged. Existing open positions and their protection are not
re-evaluated by this entry-only policy.

## Verification and rollback

Verification requires focused feature/entry/runtime tests, the complete CPC
execution suite, container-side compilation, a fresh snapshot containing the
new fields, and runtime evidence that mature candidates are demoted while
ordinary candidates retain their previous routes.

Rollback restores `cpc_feature_snapshot.py`, `cpc_entry_quality.py` and
`cpc_entry_quality_policy_v1.json` from the deployment backup, then restarts
only CPC snapshot and V4 manager services. Collector and position-protection
services are outside this change.

## 2026-09-23 parabolic-extreme addendum

The first natural case after the initial guard, POWRUSDT Long, exposed a
narrow hole in the strong/young exception. Its decision bar had RSI14
`91.5462`, EMA20 distance `5.9307 ATR`, 4h return `9.9787%`, close location
`0.9933`, momentum acceleration `+0.03714` and trend age 4. The positive
acceleration and young age bypassed the original conjunction, so the candidate
used `EARLY_CONTINUATION` without a closed 5m confirmation. It stopped after
7m45s for `-1.68156180 USDT` (`-1.0833R`). Execution filled at the planned
`0.0700`; this was an entry-route error, not latency or slippage.

The frozen 38-row cohort plus POWR does not support removing the strong/young
exception generally: the nine bypassed rows contain six wins, three losses and
`+7.641448 USDT`. A narrower preregistered extreme conjunction does:

```
RSI14 >= 90 AND EMA20 distance >= 5.0 ATR
```

It selects only KERNELUSDT and POWRUSDT in that 39-row evidence set; both are
stops with combined net `-3.446982 USDT`. Sample size is only two, so this is
not an economic-performance claim. It is a conservative structural override:
at this extreme, positive acceleration no longer authorizes an unconfirmed
early entry. The candidate is not rejected; it must use the existing
`RETEST_RESUME` path. All less-extreme strong/young candidates, including the
six observed winners, retain their existing route.
