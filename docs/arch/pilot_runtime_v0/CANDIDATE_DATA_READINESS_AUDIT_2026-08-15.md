# Candidate historical data readiness audit — 2026-08-15

Status: **REPLAY DEVELOPMENT READY / PROMOTION NOT READY**

Scope: the ten Demo execution symbols and mandatory `1h -> 15m -> 5m`
timeframes. Source of truth was the live server at
`/srv/ai-server/trading/data_lake`; old derived reports were not used.

## Capacity

- Server filesystem: 914 GB total, 464 GB used, 412 GB available (53% used).
- Complete data lake: 83 GB.
- Candidate 10-symbol kline/funding inputs are small relative to available
  capacity. Disk capacity is not a blocker.

## Kline coverage

- All 30 required symbol/timeframe streams exist.
- Common continuous window: **2026-02-12 through 2026-05-18 (96 days)**.
- BTC, ETH, XRP, DOGE and BNB end on 2026-05-18; SOL ends on 2026-06-19.
- LINK, ADA, AVAX and SUI end on 2026-06-19.
- No duplicate daily filenames or calendar gaps were found inside each stream's
  reported range.

The complete common window was opened and parsed, not inferred from filenames:

- 2,880 daily ZIP files;
- 391,680 OHLCV rows;
- expected rows per day: 24 (1h), 96 (15m), 288 (5m);
- ZIP/member, row count, timestamp cadence, duplicate timestamp and OHLC
  geometry failures: **0**.

Verdict: sufficient to build and debug deterministic replay; too short and
stale to support a credible final promotion conclusion by itself.

## Funding coverage

- All ten symbols have seven monthly parquet partitions (2026-02 through
  2026-08).
- Nine symbols contain 536 observations through 2026-08-10; BTC contains 533
  through 2026-08-09.
- Duplicate timestamps: 0. Read/schema/symbol failures: 0.
- Funding can be used in all-cost simulation for the common kline window.

## Point-in-time metadata

Promotion remains fail-closed because historical revisions are unresolved for:

- contract status;
- tick size, lot size and minimum notional;
- maker/taker fee schedule;
- complete listing/delisting interval evidence.

The existing immutable acquisition smoke run dated 2026-08-13 contains current
`exchangeInfo` and official announcement discovery bodies, but
`metadata_revisions.jsonl` is empty and its own verdict is
`RAW_ACQUIRED_EXTRACTION_PENDING_NOT_PROMOTION_ELIGIBLE`. Current exchange
settings must not be backdated into the February-May dataset.

## Allowed next work

1. Build deterministic replay against the clean 96-day common window for
   plumbing, causality, event counts and parameter-domain feasibility.
2. Keep every candidate cohort promotion-blocked.
3. Extend kline history and obtain/extract official effective-dated metadata.
4. Freeze parameter domains only after coverage and metadata manifests are
   immutable and independently validated.

No Collector, runtime, V4, order, risk or exchange state was changed by this
audit.
