# Unselected first-cross geometry attribution

Economic remedy remains OPEN. No strategy, stop, gate or V4 change promoted.
Report v2 is authoritative; v1 predates explicit monotone-arrival validation.
That validation changes no event, geometry or outcome in this archive.

## Source and verification

522 symbols, 45414 committed public closed-5m receipts, 801 distinct window-owned
first motif crosses (332 long, 469 short), zero unavailable symbols.
Every cross is retained for each of three predeclared geometries: 2403 rows.
Input bytes match the already reconstructed archive; terminal segment head was
verified. Partition genesis remains unverified: do not call identity global.
Price and receipt clocks are contiguous/monotone, positive OHLC and public
source/closed/open-clock semantics validated. No candidate shortlist is used.
8 payoff +13 observer +5 cohort tests PASS. No live service or exchange writes.

## Observations, not actual trading PnL

Fixed reference at cross close, existing 2R target, 120-minute followup.
These rows use PUBLIC OHLC, NOT authenticated entry/exit fills. First-receipt
partial bars, dual touches, opening gaps and archive truncation remain explicit.
Resolved-only means do not represent all-event expectancy or portfolio returns.
The 10bp round-trip cost is a declared stress assumption, not observed costs.

| Geometry | Target first | Stop first | No touch | Censored | Invalidated pre-signal | Ambiguous/gap |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Trailing 3-bar control | 101 | 398 | 149 | 123 | 0 | 30 |
| Latest opposing confirmed turn | 27 | 143 | 266 | 155 | 209 | 1 |
| Opposing frozen outer boundary | 23 | 101 | 361 | 208 | 107 | 1 |

All three resolve to negative ideal +2/-1R conditional means before costs.
Do not compare those different resolved denominators as stop-quality rankings.
Matched control/latest: 157 common-resolved, 126 stop/stop, 24 target/target,
4 target->stop, 3 stop->target. Matched control/outer: 116 common-resolved,
91 stop/stop, 20 target/target, 2 target->stop, 3 stop->target.
Both stop AND target change with risk width; this is geometry, not a pure
stop-only experiment. Many wider plans simply remain unclosed, not winners.

## Source-level implication

First-cross freshness and a causal four-turn identity still do not demonstrate
directional payoff. Repositioning invalidation is not supported as the cure.
An unbroken CLOSED-price motif also does not guarantee an untouched WICK-based
structural stop: 209 latest-turn/107 outer proposals were already touched before
the signal. Those counts concern these hypothetical plans, NOT known defective
native stop orders. They are recorded as invalid proposals, never resurrected.

This resolves an architectural distinction: formation facts cannot on their
own authorize an entry, and a structural invalidation contract must share the
same price semantics as the actual stop. Future planning must carry the original
setup, its invalidation history, attainable target evidence and costs together;
neither hourly refresh nor a newly smaller risk distance can repair old structure.

## Next work

Keep current financial path unchanged. Trace the native planner's original
formation, live-entry geometry and invalidation semantics through the already
verified actual closures, distinguishing a genuine contract inconsistency from
a different hypothetical strategy. Do not install the hypothetical invalidation
test as a new live gate. Economic qualification is still unresolved; no winning
shape/hour/symbol or fitted threshold has been selected from this short window.
