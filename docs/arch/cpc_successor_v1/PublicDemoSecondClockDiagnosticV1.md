# Public/Demo same-second precision follow-up V1

2026-10-16. Research/order authority NONE. Frozen BEFORE aggregate-trade
outcomes. Exploratory refinement after inspecting minute bounds, not holdout.

Reuse ALL28 identities/actual quantities/owned timestamps from the minute
protocol. No new trade selector. For EVERY entry and realized exit child,
query exactly its exchange-updateTime UTC second [floor(t/1000)*1000,+999].
Keep all cases, not only minute-range outliers or losing trades. Deduplicate
identical symbol/second queries. At most64 unsigned Public aggTrades CLI
invocations, one worker, >=1.5seconds between invocations. CLI internal retry
count unknown. Stop on CLI/rate-limit failure; no outer retry. <=1000records
per query, <=32MiB total. Empty or1000-record saturated bucket UNKNOWN; do not
silently assume a full bucket or paginate after results. No Demo fetch/write.

Validate positive finite price/quantity, unique ordered aggregate IDs, trade
timestamps inside the fixed second. Only returned ordinary market aggregate
trades are covered; do not call this a complete all-event tape or book snapshot.
Official API reference:
https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Compressed-Aggregate-Trades-List

Apply the SAME signed quantity-conserving cash outer-bound formula as the
minute protocol to min/max returned price in EACH endpoint second. Use actual
Demo entry/exit quantities; no chosen tick, favorable sequence, stop rewrite,
re-entry, funding or management simulation. Same-Demo-fee subtraction is only
an accounting sensitivity, not actual Public net PnL. Sum only fully observed
cases and report every missing endpoint/case. No independent-trade confidence
claim. Market prices, depth and feasible fills for the position size differ.

Provider timestamp alignment is assumed at one-second bucket resolution, not
independently measured clock synchronization. A position outside Public bounds
is diagnostic evidence of a cash/price mismatch at those recorded clocks, not
a proof of precise slippage or broker error. Compare both directions/outcomes.
Neither a positive nor negative total proves a tradable Public policy: entry
admission, quantities, closing behavior and fees can differ by environment.
No live strategy/gate/risk/config/service/order change follows automatically.
