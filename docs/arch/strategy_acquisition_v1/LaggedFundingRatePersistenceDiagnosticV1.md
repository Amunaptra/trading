# Lagged funding rate persistence diagnostic V1 — 2026-10-17

Run after frozen readiness:1443proposals/1406provisional capacity selections,
March–April2026 only. Do not revise proposal side, rank, clocks, cost hurdle,
capacity or universe after looking at this diagnostic.

For EVERY selected candidate, query the SAME pinned cache's observed payments
strictly inside(entry,exit). Exact-boundary observations are timing-ambiguous.
No observed payment is UNKNOWN, never a zero receipt. Multiple observations
remain explicit and are not collapsed to make a single-target forecast look good.
Preserve all1406selected identities, including missing/boundary/multiple cases.

For one observed payment only, report whether its sign matches the lag forecast
and signed RECEIVER RATE in basis points (+rate for SHORT,-rate for LONG).
Show mean/median conditional on these observed targets and counts above the
frozen10/20/40bp friction scenarios. These are RATE-only diagnostics, NOT entry-
notional cash, return, net PnL, Mark settlement or executable income. Price
movement/fees at exit notional/liquidity/SL/TP/liquidation are not evaluated.
No inference that an expected coupon surviving fees establishes positive edge.

Use existing funding bytes only, with exact readiness manifest hashes before/
after. No data download, API/Collector call, prices, source/config/order write.
Keep cache provenance/publication-clock limitations. Verify the pure assessment
and all candidate/time/rate matches independently using a DuckDB interval join.
Future rates are OUTCOMES only and cannot feed back into proposal selection.
