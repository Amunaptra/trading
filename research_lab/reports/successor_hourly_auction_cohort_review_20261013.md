# Whole-event hourly failed-auction result: not qualified for live promotion

## Scope and authoritative evidence

Fixed contract `successor_hourly_auction_cohort_contract_20261013.md`, sealed
official 1m archive (10 assets, February2025-January2026). ALL 87,600 hourly
closes and 5,256,000 minutes per pass; two primary streaming passes per symbol,
one independent verification pass. No new requests or live module changes.
Annual source result manifest SHA:
`d25145ab85219d22112710a793ff75623c07fb2f2b1f70fda70bed9d0798c280`.

4,235 converging/balanced candidates: 784 owned births, 3,079 recorded but
suppressed while an earlier escaped owner persisted, 372 already-breached
forming ranges. Of owned births, 373 replaced before any escape, 371 produce
an opposite-return price observation, 8 overshoot the entire range, 23 return
after/equal to center, and 9 escaped owners remain right-censored. Nothing is
silently dropped from the birth denominator. These are price events, not orders.

## Own-stop/center paths, not a synthetic 2R rescue

All 371 observations have known minute paths within the fixed 24h horizon:
194 target first, 141 stop first, 36 horizon marks. No unresolved minute order
or open-gap path happens in this particular cohort; the code preserves UNKNOWN
when present. A horizon mark is not a target hit, actual closure or execution.

| Fixed group | Observations | Gross mean bp | 10bp stress mean bp | Gross mean R |
|---|---:|---:|---:|---:|
| All | 371 | +0.58259 | -9.41741 | -0.03055 |
| Long | 207 | -8.12041 | -18.12041 | -0.04603 |
| Short | 164 | +11.56748 | +1.56748 | -0.01101 |

One bp=0.01%. Stress is a fixed round-trip proxy, NOT measured fees, funding,
slippage or net-USDT. Short's small positive notional proxy is not ignored, but
is not robust economic qualification: no unseen validation, actual receipt,
book/funding/portfolio proof, and gross risk-normalized mean remains negative.
Do not select the best assets/months after seeing these results.

## What this exposes, and what it does not prove

194 target hits do not imply profit: 228 of 371 targets offer below1R; median
target reward/risk is 0.779146. Gross average notional return is only0.005826%,
so even the fixed0.10% stress exceeds it. This fixed combined method is not a
solution for the existing engine's losses. Neither thresholds nor targets
were changed to improve the result.

Post-result descriptive source-clock check (NOT a selection rule): escape to
return median3h, minimum1h, maximum4593h;76 returns occur more than24h after
escape. A sticky owner can therefore call a return to a many-month-old range
a failed auction. That is not automatically a fresh failed breakout. It exposes
the absence of an explicit observed-acceptance terminal state in this hypothesis,
but does NOT justify an arbitrary age/TTL gate or a hindsight winning subset.
This clock diagnosis is separate from the 24h AFTER-entry payoff horizon.

## Verification and boundaries

89 tests pass on Windows and NAS without skips. Independent brute-force
full-history construction (not bounded-observer extrema) matches every candidate,
owner transition, observation identity and own geometry over ALL87,600 hours.
Independent raw-minute barrier/payoff computation matches all371 paths exactly,
without tolerance for financial values. The oracle's initial integer synthetic
price hash mismatch was corrected to the declared canonical float price type;
no admission/price/target rule or annual primary output changed.

No claim of full annual Windows/NAS calculation parity: annual tapes are on NAS.
Local files are byte-verified copies of the NAS outputs. Passing synthetic tests
is not profitability; independent oracle agreement establishes implementation
consistency, not alpha. This annual dataset was previously inspected for other
hypotheses: no untouched holdout is claimed. Overlapping hypothetical observations
are evaluated separately; real cash/capital/max10/leverage/portfolio not simulated.

## Decision and remaining work

Do NOT promote this fixed combined source into V4 or add a late-return age veto.
Keep source-native c9 admission and financial runtime unchanged. The original
engine-loss correction remains OPEN. A source revision would first need a causal,
outcome-independent distinction between accepted escape and failed escape,
not another financial filter. That hypothesis is not implemented or approved by
this report; this negative combined result cannot be relabeled an economic cure.

Cold immutable pack and timestamped ops-document backup only. Rollback discard
the research component/pack or restore the two ops documents from that backup.
