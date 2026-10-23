# Exact archived entry books: feasibility is not persistence

## Provenance and verification

All seven frozen natural trades match exactly one archived MARKET_JOB_RESULT
variant via the immutable signal plan's join_evidence_id, symbol, side and close.
The full cost payload hash, market source references, observed clocks, original
stop/target and plan cost agree. Same committed coverage head verified:
907,643,246 bytes / 293,701 records. Genesis and historical code ancestry are
not independently verified. The archived audit omits part of the full join, so
this does not claim a full original join digest replay.

Current local/live entry_market_join_v2, liquidity_cost and coverage worker
source hashes agree. Pure cost recomputation matches each archived cost payload
exactly, including its evidence ID; network transport was disabled during this
replay. All 43 local and same 43 Linux tests pass (six new extraction/feature
tests plus existing breadth/comparison/collector/cost/join tests).

## Actual measurements

Imbalance is (bid notional - ask notional)/(bid + ask), multiplied by trade
direction. The near measure includes recorded levels within 10bps of each
side's best price. Visible-level totals contain at most 20 recorded levels per
side, not the whole book. Microprice uses top bid/ask quantities. These are
stocks of displayed orders at one instant, not executed aggressor flow or
order persistence. No thresholds were searched.

| Trade | Actual close | Estimated cost R | Directional near-book imbalance |
|---|---|---:|---:|
| OGN Long | Profit lock | 0.0723 | -0.418 |
| MINA Short | Profit lock | 0.1367 | +0.062 |
| ZK Short | Stop | 0.0706 | +0.127 |
| W Short | Stop | 0.0898 | +0.156 |
| AERO Short | Stop | 0.1065 | +0.294 |
| KAIA Long | Stop | 0.1276 | -0.215 |
| LUMIA Long | Profit lock | 0.0936 | -0.043 |

Join clocks are 1.590–1.836 seconds after their respective closed signals.
This is Public capture/feasibility timing, not Demo fill latency or proof that
no execution slippage occurred. Cost estimates and displayed quantities overlap
stops and profit locks. A positive instantaneous direction-adjusted near-book
imbalance does not separate the stopped shorts from the successful short.
This selected seven-case cohort does not validate a directional book rule.

## Source limitation and next diagnostic

Direct source inspection confirms the entry join checks timestamped executable
book walks, fees and fixed stop/target geometry. It does not measure continued
aggressor buying/selling. The closed-5m adapter retains total base volume but
does not retain taker-buy volume, quote volume or trade count. Missing realized
flow is not zero flow and is not established as the cause of these losses.

A read-only header/sample check of the existing BTC February 2025 archive finds
volume, quote_volume, count, taker_buy_volume and taker_buy_quote_volume already
on disk. This is historical closed-candle data, NOT authenticated live receipt
evidence and not the recent microcap universe. Next assess those causal flow
fields against the unchanged native candidate cohort, without fitting thresholds
or adding another gate. Do not label feasibility approval as economic direction
approval or treat a new indicator field as a proven replacement strategy.

No runtime source, configuration, service, Collector, V4, order or financial
rule changes. Economic root remedy remains OPEN.
