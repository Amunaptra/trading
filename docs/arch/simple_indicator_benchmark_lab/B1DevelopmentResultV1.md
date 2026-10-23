# B1 EMA21/55 Development Result V1

Status: `DEVELOPMENT_FAILED_PORTFOLIO_NOT_PROMOTION_ELIGIBLE`

This record supersedes the local-only data blocker recorded in
`B1DevelopmentRunBlockedV1.md`. The frozen B1 code and specification were
deployed to the canonical project host, where the official monthly archives
are available, and were run against Development only. Validation and Holdout
were not accessed.

## Seals and scope

- Strategy: `simple_indicator_benchmark_ema_cross_b1_v1`
- Spec payload SHA-256:
  `8b3d374984c26a93f1b3148f7bea0f8bd8dc7f5e99e7e8d66e8e1fc835f5c5dd`
- Report payload SHA-256:
  `fd2402f50768a78291f7ccc3739cebe36758c18e54915d04521911dbb38c5f9b`
- Report file SHA-256:
  `61b6dcc0f0998ec8843edd806be09c3f3a6366f10f1c8a6c8b92f2d47d14b8e7`
- Development window: `2025-02-01T00:00:00Z` inclusive to
  `2025-12-26T00:00:00Z` exclusive.
- Universe: the frozen core 10.
- `validation_read=false`; `holdout_read=false`.

## Portfolio result

| Variant | Campaigns | Mean gross | BASE net | STRESS net | Legacy 26 bp | Legacy 39 bp |
|---|---:|---:|---:|---:|---:|---:|
| RAW | 1,312 | -2.4581 bp | -20.5318 bp | -28.5830 bp | -28.4581 bp | -41.4581 bp |
| TREND | 273 | +0.4396 bp | -17.5789 bp | -25.6332 bp | -25.5604 bp | -38.5604 bp |

The existing causal `MarketContextV0` TRENDING filter reduced campaign count
by 79.2% and improved mean gross return by about 2.90 bp per campaign, but it
did not create a portfolio-level edge. Both preregistered variants fail BASE
and STRESS after cost. RAW also fails before cost; TREND is effectively flat
before cost.

## Decision

- B1 fails Development at the fixed-universe portfolio level.
- Validation and Holdout remain closed and must not be opened for B1.
- No V4, allocator, collector, service, config or exchange integration is
  authorized by this result.
- DOGEUSDT TREND was individually positive in Development, but selecting it
  after observing the outcome would violate the frozen universe and the
  no-post-outcome-symbol-selection rule. It is evidence for attribution only,
  not a survivor or promotion candidate.
- B1 remains useful as the first control-group measurement: the regime layer
  improved the implementation but could not overcome the strategy's weak
  gross expectancy and transaction friction.

## Evidence

- Machine-readable report:
  `research_lab/reports/simple_indicator_b1_development_v1_20260817.json`
- Live focused tests: `27/27 PASS` using
  `research_lab/alpha_program_v1/.venv/bin/python`.
- The first system-Python attempt failed before code execution because that
  interpreter did not contain pandas; the project alpha-program virtual
  environment was then used successfully.

