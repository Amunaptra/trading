# Same-session authoritative input reconciliation V1 — 2026-10-17

The conditional cached screen is already inspected (242observed/2outside slots).
This is NOT an untouched confirmation. Use the exact SAME244slot rule and
fixed5/10/20bp scenarios. No hour/side/symbol/date/search change.

Reconcile14monthly Binance USD-M archives: BTCUSDT and ETHUSDT hourly klines
February–April2026 (6files); fundingRate February–May2026 (8files). For each,
request the official `.CHECKSUM` from https://data.binance.vision/ and verify
the byte hash of an existing matching raw archive, otherwise download only that
archive to the isolated research stage. Maximum28CDNrequests,1MiB/file,
8MiBtotal, single worker; stop on any error/redirect/rate limit, no outer retry.
No trading API/credentials, new market feed, Collector or service changes.
Binance archive documentation:
https://github.com/binance/binance-public-data#checksum.

Validate one safe expected CSV member per zip, unique exact hourly clocks,
finite positive OHLC and funding metadata/timestamps. Funding rates are exact
CSV decimals. Replay ALL244prescribed slots from authoritative inputs, regardless
of cached agreement. Compare each prior source direction/identity and recorded
cash components; discrepancies are preserved, not patched by tolerance/dropping
observations. Authoritative replay does not rewrite old Parquet or old outputs.

All timing, fixed-quantity fee and funding-ownership bounds of the original
screen remain unchanged. Trade-hour open remains a settlement-Mark proxy,
source publication receipts remain unproved, no actual fills/SL/TP/liquidation
or portfolio return is created. A positive result still cannot promote V4.
Retain failed acquisition if one occurs; inspect its terminal process before
any separately authorized/declared resume. Source hypothesis goal remains OPEN.
