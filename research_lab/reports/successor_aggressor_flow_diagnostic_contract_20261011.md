# Aggressor-flow diagnostic: declared before outcome partitions

Question: the existing native price mechanism ignores executed directional
flow. Does already-available historical flow differentiate its fixed candidate
paths, rather than merely echoing total volume or candle direction?

Use the unchanged native longitudinal candidate files for all ten previously
declared coins and all twelve archived months, February 2025–January 2026.
Keep its original 1600-hour warm-up and earliest symbol/side/hour convention;
do not rerun or modify the entry builder, stop, target, barriers or outcomes.
All raw observed candidate rows must remain auditable before any deduplication.
Validate each candidate-file hash against the published native manifest.

Read existing 5m ZIP CSVs only. Validate archive hashes, complete month grids,
OHLC, finite nonnegative base/quote volumes, integer trade counts, and taker-buy
amounts in [0,total]. Compare price/timestamp inputs with the original archive
proof. New downloads and exchange requests are prohibited.

For each original signal close, derive direction-adjusted executed-flow balance
from (2*taker_buy-total)/total for base and quote units separately. Measure the
signal candle and its preceding 12 closed 5m candles; report each separately.
Zero total volume is undefined, never filled with a neutral zero. No future
candles, final outcome or later return enters the feature calculation.

Report continuous distributions and fixed positive/zero/negative sign cells,
which describe the physical buy/sell balance, not an optimized cutpoint. Keep
all sides, routes, coins and months; include unknown/missing/zero-volume cells.
Preserve the native 120m and 24h target/stop/no-touch/censored/dual-touch labels.
No resolved-only percentage may be called unconditional expectancy or win rate.

Historical close+1ms visibility is an explicit archive assumption, not proof
these values were contemporaneously received by production. These months have
already been examined and are diagnostic, not untouched validation. No book,
Demo basis, order fills, profit lock, portfolio capacity or fees are recreated.
Do not promote a gate, threshold or replacement strategy from this diagnostic.
Live trading and Collector remain untouched; economic remedy is unproven.
