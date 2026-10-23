# Impulse Market-Data Source Audit - 2026-08-01

Authority: read-only Strategy event ledger plus Binance Futures public klines.
This report is not an execution input and did not write to V4 or Binance Demo.

## Scope

- Event window: `2026-07-31 00:00 +03` onward.
- Unique Demo-OHLCV impulse `entry_ready` events: `98`.
- Symbols: `56`.
- Public replay inputs: closed `5m`, `15m`, and `1h` bars ending at
  each original event timestamp.
- Frozen signal checks: 20-bar median volume ratio `>=1.5`, same-event
  range break and side, and three-bar 5m continuity.
- Public source: `https://fapi.binance.com/fapi/v1/klines`.
- Fetch errors: `0`.

## Source Divergence

| Check | Passed | Total | Rate |
|---|---:|---:|---:|
| Same public event and direction | 34 | 98 | 34.7% |
| Public volume ratio >= 1.5 | 69 | 98 | 70.4% |
| Public 5m continuity | 94 | 98 | 95.9% |
| All checks confirmed | 33 | 98 | 33.7% |

- Demo median signal volume ratio: `31.304x`.
- Public median signal volume ratio: `1.998x`.
- `64/98` Demo entry-ready events did not reproduce the same public
  price-structure event.
- `29/98` had public volume ratio below the frozen `1.5x` threshold.
- The dominant mismatch is price/event structure, not only volume.

## Closed-Trade Economic Join

All `31` closed impulse trades joined exactly by execution identity.

| Cohort | N | W/L | Net USDT | Expectancy | Peak-PnL sum |
|---|---:|---:|---:|---:|---:|
| Public confirmed | 7 | 0/7 | -7.9658 | -1.1380 | 1.0024 |
| Public not confirmed | 24 | 8/16 | -2.2305 | -0.0929 | 30.1074 |

The confirmed cohort is small and cannot establish a stable expectancy, but
it is sufficient to reject a naive public-confirmation gate as an immediate
repair: in this sample it selected only losing trades and removed every
winner.

## Verdict

1. `SOURCE_DIVERGENCE_CONFIRMED`: Demo and public markets do not describe
   the same impulse event often enough for their fields to be mixed as if
   they were one market.
2. `HYBRID_GATE_REJECTED_FOR_NOW`: adding public volume/continuity as a
   gate on top of Demo signal geometry is not supported by the observed
   closed-trade cohort.
3. `IMPULSE_EXECUTION_REMAINS_OBSERVE_ONLY`: more Demo execution would
   collect evidence under a known-invalid volume/event semantic.
4. The next valid test is a fully coherent public-market shadow replay:
   derive price structure, volume, entry and outcome from the same public
   source, while keeping Binance Demo execution and all capital wiring
   disconnected. It must not reuse Demo-generated candidate membership.

Artifacts:

- `research_lab/reports/impulse_market_data_source_audit_latest.json`
- Script: `research_lab/scripts/audit_impulse_market_data_sources.py`
- JSON SHA256:
  `4c7f90be86167af6e1b4aad71898631406aaa74f2991166ed16c315c93b49074`

Signed: OpenAI Codex - IMPULSE_SOURCE_DIVERGENCE_READ_ONLY_AUDIT

