# EMA Walk-Forward External Validation V1

Status: `VALIDATION_ONLY` / `NOT_PROMOTION_ELIGIBLE`

Source: Mroziewicz and Slepaczuk, arXiv:2602.10785.

Report payload SHA-256: `53867ec9f364f77c2dfb210066c66b04954b933b78d61d5026ad49ae12637464`

## What was tested

The source's published 1h EMA crossover family was applied to current Binance USD-M futures candles for BTCUSDT, ETHUSDT, and BNBUSDT. Every walk-forward segment selected one of 30 published fast/slow EMA pairs using only its training window. The selected pair was then frozen for the subsequent test window.

Two source-selected variants were tested:

- 7 train days + 28 test days
- 14 train days + 10 test days

A signal formed on completed close `t` was applied to the next 1h log return. Each unit of position change cost 0.1%; a long/short reversal cost 0.2%.

## Dataset hygiene

All three symbols had one shared 25-hour outage gap between 2026-07-17 and 2026-07-18. No candles were synthesized. The benchmark used the longest contiguous 1h block and discarded the 360 post-gap rows, preventing a train/test segment from crossing the outage.

## Results

| Symbol | Variant | Net return | Gross return | Sharpe | Max DD | Turnover | Reversals |
|---|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 7/28 | -9.10% | +3.42% | -0.683 | -23.15% | 129 | 64 |
| BTCUSDT | 14/10 | +3.36% | +10.52% | 0.399 | -19.68% | 67 | 33 |
| ETHUSDT | 7/28 | -32.54% | -22.94% | -2.166 | -41.19% | 133 | 66 |
| ETHUSDT | 14/10 | -14.12% | -8.54% | -1.435 | -39.51% | 63 | 31 |
| BNBUSDT | 7/28 | -15.03% | -4.87% | -1.234 | -23.89% | 113 | 56 |
| BNBUSDT | 14/10 | +5.68% | +13.00% | 0.689 | -12.35% | 67 | 33 |

The 7/28 variant lost after costs on all three symbols. The 14/10 variant was positive on BTC and BNB but negative on ETH; its equal-symbol mean compounded result was -1.69%. Cost materially damaged both positive cases, and drawdowns remained too large for a deployment claim.

## Verification

- Four golden/leakage tests passed locally and in the live research venv.
- A separate manual EMA recursion and return/cost loop independently reproduced gross return, net return, and turnover for all six results to below `1e-12` absolute error.
- The JSON output carries `promotion_eligible=false` and `NOT_PROMOTION_ELIGIBLE`.

## Verdict

`FAIL_EXTERNAL_VALIDATION`

This published strategy family does not provide a stable current-market edge across the three reference assets after its own stated costs. It must not be connected to V4. This is one exact external benchmark result, not evidence that every externally sourced strategy fails.

Funding, futures basis, spread variation, and source-period replication are not modeled. Those omissions can only weaken deployment confidence; they cannot promote this result.
