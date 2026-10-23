# BTC ATR Breakout External OOS V1

Status: `VALIDATION_ONLY` / `NOT_PROMOTION_ELIGIBLE`

## Source

- TradingStrategy.ai `getting-started` notebook `scratchpad/btc-atr-new/07-bitcoin-break-atr-six-years.ipynb`.
- First public commit: `3766ba60305b14ac562ff0b67d4b13d8a738bf79`, 2024-08-22 13:51:23 UTC.
- Frozen notebook SHA-256: `65bb42acc029e6ac8d7ad1a92ac31b14563604232e176e6c654aef1acd91927b`.
- Source claim: 2018-2024 BTC spot, 792.15% cumulative return, Sharpe 1.26, PF 1.34, maximum drawdown -27.82%.

## Independent OOS

- Window: `[2024-08-23T00:00:00Z, 2026-08-02T00:00:00Z)`.
- Market: Binance USD-M BTCUSDT futures.
- Data: 33 checksum-verified Binance Vision archives per timeframe; 68,064 x 15m and 204,192 x 5m bars; zero gaps.
- Frozen mechanism: long-only, ATR(45) breakout at 2.35 ATR from the hourly anchor, prior-completed-day ADX(20) direction, 5% initial stop, +3% trail activation, 1% 5m trail.

## Result

| Cost view | Trades | Compounded | Expectancy/trade | PF | Max DD |
|---|---:|---:|---:|---:|---:|
| Gross | 61 | 18.49% | 0.3636% | 1.202 | -18.57% |
| Source 7 bp/side | 61 | 8.79% | 0.2233% | 1.121 | -20.17% |
| Conservative | 61 | 1.11% | 0.1030% | 1.054 | -21.49% |

- Wins/losses: 39/22.
- Exit split: 39 trailing stop, 22 initial stop.
- Median MFE/MAE: +3.707% / -3.146%.
- Independent arithmetic reproduced conservative return, expectancy, PF, and max drawdown exactly.

## Verdict

`FAIL_EXTERNAL_OOS`. Capacity passed, but conservative PF missed the frozen 1.15 gate. The mechanism has weak gross movement capture, but costs and drawdown leave no deployable edge. No V4/runtime binding is authorized.
