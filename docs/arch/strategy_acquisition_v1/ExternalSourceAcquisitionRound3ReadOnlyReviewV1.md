# External Source Acquisition Round 3 - Read-Only Review V1

- Date: 2026-08-10
- Status: `READ_ONLY_REVIEW`
- Promotion authority: `NOT_PROMOTION_ELIGIBLE`
- Verdict: `NO_BUILD_CANDIDATE_PASSED_PREBUILD_GATE`
- Owner: OpenAI Codex

## Scope and boundary

This round searched for an externally specified strategy that could justify a
new implementation effort. Published claims were not accepted as evidence.
Where source code or an exact rule set existed, the rule was reproduced or
tested on data after the source's publication window.

No runtime, config, service, V4, Shadow, exchange order, or capital setting was
changed. MarketRegimeV1 remains intact and was not part of these failures.

## 1. Hyperliquid versus Binance perpetual funding spread

Source and reproduction:

- Tony Lau (2026), Zenodo replication package:
  `https://zenodo.org/records/20938723`.
- Downloaded package MD5 matched Zenodo:
  `349A2FFD5922859338A3BA59FBCB40DF`.
- The package's `cross_venue.py`, `realistic_cross_venue.py`, and
  `cross_venue_multi.py` reproduced their frozen published outputs.

Independent current measurement:

- Last 90-day annualized funding spread: BTC `1.644%`, ETH `3.5901%`, SOL
  `3.0804%`, DOGE `1.2717%`.
- Last 7-day annualized spread: BTC `-1.344%`, ETH `3.3622%`, SOL `1.5421%`,
  DOGE `0.5199%`.
- Pristine forward-style window `2026-06-27..2026-08-09`, 44 complete days,
  synchronized end-of-day basis proxy and full entry/exit cost:

| Asset | Net at 20 bps | Annualized | Return on capital at 3x |
|---|---:|---:|---:|
| BTC | 0.0184% | 0.153% | 0.229% |
| ETH | 0.2646% | 2.195% | 3.293% |
| SOL | 0.0740% | 0.614% | 0.921% |
| DOGE | -0.1497% | -1.241% | -1.862% |

At 40 bps, only ETH remained slightly positive: `0.536%` annualized and
`0.804%` return on capital at 3x.

Material source limitations:

- Binance premium was cached as a daily mean, not synchronized raw hourly
  marks.
- The realistic basis calculation uses the change in daily mean premium. This
  smooths basis risk and can overstate Sharpe and understate drawdown.
- Cross-venue legging, re-hedging, venue failure, and realized execution costs
  are incomplete.
- One static round-trip cost is amortized over the whole historical sample.

Decision: the mechanism can exist, but current net economics are far below the
operator target and do not justify a cross-venue build.

## 2. Public 4h SMA200 trend rule

Source:

- Repository: `https://github.com/iolufemi/crypto-trend-research`.
- Frozen commit: `9be65102e5e2e2a08171a180895895f30d049e41`.
- Source claim: 4h SMA200 long/flat with volatility targeting, approximately
  35% CAGR, 1.15 Sharpe, and -30% maximum drawdown through 2026-03.

Independent Binance Spot forward measurement with the fixed source rule and
`0.1%` cost per side:

- `2026-06-29..2026-08-09`, 252 bars: return `-5.578%`, CAGR `-39.28%`,
  Sharpe `-1.991`, max drawdown `-7.229%`, 9 entries.
- Broader `2026-04-01..2026-08-09`: return `-0.884%`, CAGR `-2.44%`, Sharpe
  `0.013`, max drawdown `-13.927%`, 13 entries.

Decision: the short forward window is not a formal universal falsification,
but it supplies no positive prebuild evidence.

## 3. Donchian ensemble for Bitcoin and altcoins

Source:

- Paper: `Catching Crypto Trends: A Tactical Approach for Bitcoin and Altcoins`.
- Primary PDF:
  `https://concretumgroup.com/wp-content/uploads/2026/02/Catching-Crypto-Trends.pdf`.
- Frozen rule: daily Donchian horizons `{5,10,20,30,60,90,150,250,360}`;
  long at upper-channel close; monotonic midpoint trailing exit; 90-day
  volatility targeting at 25%; maximum 200% exposure; next-day return; 10 bps
  transaction cost; monthly point-in-time top-20 liquidity selection.
- Paper claim for diversified top-20: 18% CAGR, 9% volatility, 1.57 Sharpe,
  and 11% maximum drawdown.

Independent forward measurement `2025-04-10..2026-08-09`:

- BTC: return `-4.837%`, CAGR `-3.648%`, Sharpe `-0.338`, max drawdown
  `-14.959%`, cost `1.39%`.
- ETH: return `2.138%`, CAGR `1.598%`, Sharpe `0.213`, max drawdown `-14.25%`,
  cost `0.753%`.
- Exploratory current-survivor top-80 prefilter with monthly top-20 selection:
  return `-2.335%`, CAGR `-1.755%`, Sharpe `-0.376`, max drawdown `-5.961%`.

The portfolio result has current-survivor bias and is not promotion evidence.
It was used only as a cheap prebuild screen. That screen did not justify the
larger historical membership/data build.

## Rejected before implementation

`AdaptiveTrend` (arXiv `2602.11708`) was rejected at the source gate. Its
abstract and results sections describe conflicting out-of-sample endpoints,
no reproducible source package was found, and monthly optimization plus
market-cap universe lineage were not sufficiently specified.

An L2/50ms market-making candidate was also not promoted. It requires a new L2
ingestion and latency/queue-position measurement build, while the reviewed
source did not provide net executable evidence compatible with the current
Python/V4 stack.

## Decision

Round 3 found no externally sourced strategy that passed the prebuild economic
and reproducibility gate. Therefore:

- no strategy harness or live engine will be added from this round;
- no V4, Shadow, exchange, capital, service, or config change is authorized;
- MarketRegimeV1 is still a valid measurement component, not a source of edge;
- the next step is not another unsealed strategy implementation;
- Claude adversarial review remains pending until Claude is available.

The negative decision applies to the reviewed candidates and windows. It is
not a claim that all trading edge is impossible.

