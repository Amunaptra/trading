# Weekly relative-strength bounded archive acquisition V1

2026-10-16. Research only; no live source/service/config/order authority.

The frozen V1 universe remains ALL observed USD-M symbols, including the
commodity/equity references already identified. This is a mixed-instrument
relative-strength diagnostic, NOT a cryptocurrency-only replication. No leg,
date or instrument is removed or replaced using subsequent information. A
future crypto-only hypothesis would need separate pre-outcome specification.

Coverage V2 fixes26 baskets/260 legs, regardless of missing entry/exit/funding.
Plan weekly_relative_strength_acquisition_plan_20261016_v1.json contains478
unique monthly tasks: hourly formation/boundary/holding archives and funding
months intersecting every selected holding interval. No requests use a trade's
future profitability, no performance has been measured and no outcomes select
which missing records are fetched. This does NOT repair the whole ranking
universe or prove historical listing completeness.

Only anonymous GETs to data.binance.vision/data/futures/um/monthly are permitted.
Official SHA256 CHECKSUM must match bytes before admission. No redirects,
credentials, fapi endpoint, Collector calls or new service. One worker; max956
requests,4MiB per archive,64MiB admitted bytes. Existing raw archives are
read-only and reusable only after checksum validation. New files are isolated
in data_lake/research/weekly_relative_strength_v1/official_archives_v1.

404 or missing checksums stay UNAVAILABLE. Other transport errors remain errors;
no zero prices/rates, no survivor replacement, no return-driven rescan. Partial
listing/delisting months remain valid partial archives with exact row boundaries
and internal gaps; do not require a full month and exclude newly listed losers.
Schema/checksum conflicts stop acquisition rather than overwrite prior data.

Funding cadence comes from archive records. Settlement Mark is still absent;
later hourly-price substitutes must be labeled proxies. Archive acquisition
does not create an economic verdict or an executable strategy. Once sources
are pinned, reconcile coverage/selected formation facts before any PnL test.

Rollback: discard only this cold research cache/manifest if needed; no live
service, current data partition or financial position changes are made.
