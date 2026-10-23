# Weekly relative-strength V1: existing-data readiness

Captured 2026-10-16 09:51:37 UTC. Research only; no executable signal.

## Completed evidence

Frozen rule: docs/arch/strategy_acquisition_v1/WeeklyRelativeStrengthResearchContractV1.md.
One-week formation/holding, Monday UTC, prior-volume top25, five long/five short.
No lookback, direction or threshold optimization was run.

Existing hourly Parquet: 2,821 files, 158,566,990 bytes, 1,614,858 rows,
536 symbols; no duplicate symbol/open-time keys and no invalid formation fields.
Funding: 2,024 files, 10,733,948 bytes, 243,648 rows, 525 symbols;
no duplicate symbol/timestamp keys. These are existing files, not new downloads.

26 formation dates have at least25 eligible names: 2026-02-23 through
2026-08-17. First/last counts127/241. Eligibility requires169 contiguous
hourly closes for168 return intervals, unambiguous close boundaries and valid
prior-week quote volume. Seven synthetic tests of the exact SQL passed in
the existing NAS image: valid169, missing boundary, missing internal bar,
duplicate internal bar, null close, zero volume and bad close timestamp.

26 is formation coverage, NOT26 complete outcome weeks or independent trials.
The final holding interval may extend beyond the inventoried data. No outcomes,
ranking, returns, costs or statistical confidence were evaluated in this step.
The inventoried transformed files are not the entire raw archive inventory.

## Source and cost limitations

NAS source scripts download_binance_klines.py and update_recent_klines_api.py
reference Binance Vision futures/um and public fapi.binance.com respectively.
This supports intended public USD-M lineage but does not prove every current
Parquet row came from those endpoints. No row-level environment field exists.
The current Collector configuration is not proof of historical file origin.
Before return attribution, reconcile pinned selected source files against raw
archives/manifests; do not relabel the whole lake Public from script defaults.

Funding has observed rates/timestamps but no settlement Mark price. A signed
hourly-price funding estimate would be a proxy, not exact exchange cash.
Fees/spread/slippage and historical listing survival remain explicit limits.
The file inventory hash pins metadata, NOT byte contents. Subsequent measurement
must pin bytes and preserve UNKNOWN selected legs rather than drop survivors.

## Decision and next work

There is enough formation coverage to justify resolving lineage and preparing
one declared diagnostic, not enough evidence to call the source profitable.
Next: bounded raw/manifest reconciliation and full scheduled entry/exit/funding
coverage, without examining returns to select a favorable subset. Then evaluate
the frozen portfolio with explicit cost sensitivity and missing-data accounting.
SL/TP, liquidation and basket lifecycle remain separate pre-execution requirements.
Do not promote this unprotected factor measurement to Demo or borrow V4 exits.

Existing motor, orders, settings, Collector and services were not modified.
Read-only Docker execution used one DuckDB thread and192MB memory limit.
No exchange requests. Rollback is removal of cold research artifacts only.

<!-- OPS_HANDOFF_BEGIN -->
## 2026-10-16 — Approved new-source research; weekly relative-strength readiness only

Operator approved new economically motivated source research, NOT live change.
Read weekly_relative_strength_readiness_20261016.md and frozen WeeklyRelativeStrengthResearchContractV1.md.
Existing Parquet1,614,858h rows/536symbols,243,648funding/525symbols;
zero duplicate keys,26formationweeks>=25names(Feb23-Aug17),NOT26complete outcomes.
Seven exact-SQL synthetic tests passed NAS. No returns/ranking tested; no alpha
claim. Public downloader defaults support intendedlineage,not rowprovenance.
Next raw/manifest reconciliation, content pins and complete scheduled outcome/
funding coverage. No new service/source/V4/config/Collector/order change.
Prior fundingcarry already screened;200USDT totalcapitalfloorNOT binding.
<!-- OPS_HANDOFF_END -->

<!-- OPS_CHANGELOG_BEGIN -->
## 2026-10-16 — New-source weekly-relative-strength frozen contract and inventory

User-approved new-source research after no durable existing-source economic cure.
Added cold contract, bounded inventory and7SQL tests; NAS result26formationweeks,
536hourly/525fundingsymbols,no duplicatekeys. No outcomes/economic verdict yet.
No existing motor/config/service/Collector/exchange changes. Local artifacts
sealed with report in data_lake/research/weekly_relative_strength_v1/readiness_20261016.
Docs publication takes timestamped successor_full_docs backup; only adds these
sections preserving unrelated changes. Rollback cold pack/docs only.
Next prove historical rowlineage/contentidentity and full valuation coverage.
<!-- OPS_CHANGELOG_END -->
