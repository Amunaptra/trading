# Candidate development history extension — 2026-08-15

## Outcome

The candidate research lake now has twelve additional complete calendar months
for all ten symbols and all three owned timeframes:

- monthly period: 2025-02 through 2026-01;
- existing daily continuation: 2026-02 through at least 2026-05-18 for the
  common development universe;
- source: official Binance public USD-M monthly kline archives;
- monthly archive files: 360/360;
- validated closed bars: 1,489,200;
- compressed bytes: 65,366,265.

| Timeframe | Bars |
|---|---:|
| 1h | 87,600 |
| 15m | 350,400 |
| 5m | 1,051,200 |

Every ZIP was opened, required to contain one non-empty CSV, hashed, and then
revalidated by the candidate monthly loader for calendar row count, OHLCV,
timeframe interval, ordering, uniqueness and cadence. Monthly and daily paths
are separate; replay fails closed on duplicate event keys.

## Integrity

- dry-run: 360/360 `AVAILABLE`;
- dry-run manifest digest:
  `8ae62cec86c39fa1176e2f245678b63ff392ed4349463fbfac9ae39a078f4032`;
- execute: 360/360 `DOWNLOADED`;
- execute manifest digest:
  `d3827a3b910d505d5f3ea5f862ef0325c1ffa1c97f1e93394f0f88293e7722ee`;
- full local Pilot suite: 232/232 PASS;
- free primary-disk space after acquisition: approximately 411 GB.

This extends development data; it does not supply historical fees, tick/lot
revisions, funding PIT completeness or promotion authority. Candidate execution
remains false.
