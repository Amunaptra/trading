# Source Acquisition Review V1

Status: `VALIDATION_ONLY` / `NOT_PROMOTION_ELIGIBLE`

Date: 2026-08-02

## Purpose

This review stops the strategy program from renaming internally invented indicator rules as new strategies. A source is eligible only when its economic thesis, signal direction, timing, costs, and evaluation procedure are sufficiently explicit to implement without outcome-driven interpretation.

## Reviewed sources

### 1. EMA crossover with walk-forward optimization

- Source: Tomasz Mroziewicz and Robert Slepaczuk, *A novel approach to trading strategy parameter optimization, using double out-of-sample data and walk-forward techniques*, arXiv:2602.10785.
- Decision: `ACCEPT_FOR_EXTERNAL_VALIDATION`.
- Why: exact EMA set, long/short rule, transaction cost, timeframe, walk-forward selection objective, and two frozen train/test variants are published.
- Adaptation: the paper used historical spot data. This benchmark uses current Binance USD-M futures candles for external validation. It is not a reproduction of the paper's claimed return.
- Conservatism: the paper does not state return/signal alignment clearly enough. This contract applies a signal formed on completed close `t` only to log return `t -> t+1`.

### 2. Cross-sectional crypto momentum

- Source: Drogen, Hoffstein, and Otte, *Cross-sectional Momentum in Cryptocurrency Markets*.
- Decision: `INCOMPATIBLE_WITH_CURRENT_EXECUTION_CONTRACT`.
- Why: the published strategy is a weekly, long-only, top-quintile, multi-venue spot portfolio with simultaneous holdings and exchange-count eligibility. Current V4 is a one-way futures execution layer and the exact historical multi-venue universe is unavailable.

### 3. Volume-profile mean reversion with tape speed

- Source: Jayawardhana Mudiyanselage Chathura Perera, *Volume Profile Mean Reversion Strategy with Tape Speed Confirmation for Cryptocurrency Futures Markets*, SSRN 6932998.
- Decision: `SOURCE_INCOMPLETE`.
- Why: the abstract states the mechanism and cost claims, but the accessible source did not expose enough exact tape-speed, value-area, entry, and exit rules for an unambiguous implementation.

### 4. Cost-aware machine-learning Bitcoin strategy

- Source: Bysik and Slepaczuk, *Machine Learning-Based Bitcoin Trading Under Transaction Costs*, arXiv:2606.00060.
- Decision: `REJECT_DATA_LINEAGE_CONTRADICTION`.
- Why: it describes Binance BTCUSDT USD-M futures observations beginning in 2017, before the available Binance USD-M futures history. The claimed venue/instrument lineage must be clarified before its results can be relied on.

### 5. BTC ATR breakout with daily ADX regime

- Source: TradingStrategy.ai `getting-started`, commit `69db1aa69ae13942585ede0fd3d1316228df053f`, notebook `scratchpad/btc-atr-new/07-bitcoin-break-atr-six-years.ipynb`.
- Published result: BTC spot, 15m decisions with 5m stop checks, 2018-01-01 through 2024-08-14, 612 order events, 792.15% cumulative return, 1.26 Sharpe, 1.34 profit factor, and -27.82% maximum drawdown.
- Decision: `ACCEPT_FOR_POST_PUBLICATION_EXTERNAL_OOS`.
- Why: source code freezes the market, timeframe, indicators, thresholds, entry, initial stop, trailing activation, trailing distance, and fee assumption. The claimed period is not reused for validation.
- Adversarial note: the parameters appear in a research scratchpad and may have been selected on the published period. Validation therefore uses only the available 2026 Binance USD-M futures block, completed bars, prior-completed-day regime values, next-bar entry, and conservative costs. This is not a reproduction of the source return.
- Post-publication result: the notebook first appeared at `2024-08-22T13:51:23Z`. A checksum-verified Binance Vision replay over `[2024-08-23, 2026-08-02)` produced 61 trades. Conservative compounded return was 1.11%, expectancy 0.103% per trade, profit factor 1.054, and maximum drawdown -21.49%. Decision: `FAIL_EXTERNAL_OOS`; do not bind to V4.

### 6. Dynamic Grid Trading (DGT)

- Source: Chen, Chen, and Jang, *Dynamic Grid Trading Strategy: From Zero Expectation to Market Outperformance*, arXiv:2506.11921v1; official repository `colachenkc/Dynamic-Grid-Trading`.
- Source-time code: commit `4659510155abda1b448c5533a9b62e68b03c91d4`. Current repository head reviewed: `a275dd615019f90e4640ecbc77c82bf566622ddb`.
- Decision: `REJECT_NON_REPRODUCIBLE_AND_UNBOUNDED_INVENTORY`.
- Why: the published-period code assumes a fixed `open -> low -> high -> close` path inside every one-minute candle, can fill multiple grid levels on that invented path, and resets at a candle extreme instead of the first boundary crossing. The experiment has no holdout or walk-forward split and omits spread, slippage, queue position, partial fills, impact, tick/step size, and minimum notional.
- Economic ownership: lower-grid breaks retain accumulated spot coin while a fresh 100 USDT grid is funded from profits or new external capital. Old inventory is not symmetrically liquidated on later upper breaks. The tested mechanism is therefore grid plus unbounded DCA/buy-and-hold inventory, not a bounded self-financing grid edge.
- Reproduction failure: the current repository README names a nonexistent module; two function calls have incompatible signatures; current levels changed from the paper's geometric grid to an arithmetic grid. Equity-curve/MDD code, numeric result tables, source-data hashes, tests, and a locked environment are absent.
- Metric defect: reported IRR treats cash injected at different dates as if it were invested at inception. It is not XIRR, and the resulting drawdown comparison against one-time buy-and-hold capital is not like-for-like.
- Consequence: do not revive Grid V2 or build a tick replay from this source. The source does not clear the acquisition gate.

### 7. Altcoin-Bitcoin mean-reversion arbitrage

- Source: Kakushadze and Yu, *Altcoin-Bitcoin Arbitrage*, arXiv:1903.06033v2; R source is printed in the paper appendix, with no author Git repository.
- Decision: `REJECT_UNCAPTURABLE_LIQUIDITY_AND_DATA_LINEAGE`.
- Why: the liquid market-cap tiers reported negative Sharpe ratios (`-1.81`, `-1.99`, and `-0.83`). The positive headline tiers were the least liquid; the bottom tier had approximately 1,470 USD median daily volume. Fees, spread, slippage, impact, funding, futures basis, and hedge rebalancing costs were all zero.
- Data defects: the universe is selected from a later CoinMarketCap snapshot and requires complete historical records, creating survivorship bias. The eight generated data files, exclusion list, raw snapshot, and full symbol mapping were not published. The old scraper dependencies no longer provide an executable reconstruction path.
- Execution mismatch: the paper subtracts a spot-like BTC close return rather than executing a BTC hedge instrument. Current V4 has no basket parent, atomic two-leg lifecycle, hedge-ratio rebalance, or compensating unwind contract.
- Consequence: do not spend a new benchmark run on this candidate. Its apparent edge is concentrated where the published data are not executable after costs.

### 8. Delta-neutral funding carry reopened after capital-policy change

- External basis: He, Manela, Ross, and von Wachter, *Fundamentals of Perpetual Futures*, arXiv:2212.06888; BIS Working Paper 1087, *Crypto carry*; and open-source execution references that explicitly pair long spot with short perpetual futures.
- Previous decision: `NO_GO_AT_200_USDT`, because the estimated absolute return was only about 1-3 USDT per month and two legs lock capital.
- Changed premise: the operator removed the 200 USDT total-capital limit on `2026-07-30`; future capital remains unset pending performance evidence. The old absolute-profit auto-rejection is therefore no longer binding.
- Current decision: `REOPEN_FOR_MEASUREMENT_CONTRACT`, not approval to build or trade.
- Live data readiness: the server contains 1,964 Binance USD-M funding parquet files and seven monthly partitions for each of BTCUSDT, ETHUSDT, BNBUSDT, SOLUSDT, and XRPUSDT. No spot-labelled data-lake files were found. Funding is measurable; delta-neutral basis and two-leg execution are not yet measurable from the live lake.
- Required next gate: freeze a point-in-time spot/perpetual/funding dataset contract, two-leg fee/spread/slippage accounting, funding timestamp/cadence, hedge-ratio rule, legging failure and compensating unwind behavior, locked-capital return, liquidation distance, and exit rule. Only then decide whether minimal spot ingestion is justified.
- Boundary: existing V4 remains single-position execution and must not receive one leg of a carry pair. Any later demo implementation requires a separate two-leg parent lifecycle or an explicit V4 extension with atomicity failure handling.

### 9. Published 115.9% funding-arbitrage headline

- Source: Werapun et al., *Exploring Risk and Return Profiles of Funding Rate Arbitrage on CEX and DEX*, DOI `10.1016/j.bcra.2025.100354`.
- Published metadata: 60 scenarios across Binance, BitMEX, ApolloX, and Drift; BTC, ETH, XRP, BNB, and SOL; best reported six-month return 115.9%; reported possible loss 1.92%.
- Decision: `SOURCE_INCOMPLETE_NOT_A_BENCHMARK`.
- Why: the accessible primary record does not identify the best scenario's venue, asset, leverage, leg construction, timestamps, entry/exit rule, funding cashflow formula, compounding, fees, spread, slippage, impact, or in/out-of-sample split. The 115.9% number is a selected upper bound among scenarios, not a Binance expected return.
- Reproducibility: no code, dataset, supplement, checksum, seed, or frozen configuration was found in the official metadata or author publication record. Full-text access was blocked by the publisher challenge, so unavailable method details are not inferred from secondary summaries.
- Consequence: the paper can support the economic hypothesis that funding dispersion deserves measurement, but it cannot define gates or expected performance. A Binance benchmark must be independently frozen from raw spot, perpetual, funding, and execution-cost data.

## First benchmark decision

The EMA walk-forward strategy is the first benchmark because it is externally specified, mechanically reproducible, compatible with 1h candles, and cheap to falsify. Passing this benchmark would still not authorize V4 execution. Funding, futures basis, spread, and venue differences remain deployment gaps.
