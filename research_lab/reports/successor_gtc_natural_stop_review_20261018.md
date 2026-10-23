# NEW GTC short stop — 2026-10-18 read-only review

## Finding

The new GTC short closed after 118.821 seconds, net **-1.37101157 USDT excluding funding**.
Original source predicates reproduce, including the short closed-5m range crossing.
Its frozen higher-timeframe regime was **TRENDING / UP**, confidence 0.5438880968;
the current contract permits that short because regime is context, not an automatic
direction veto. This is a documented context conflict, not evidence of a side
inversion or a proven universal cause of short losses. No new veto is qualified.

Saved exact exchange evidence does not show a failed or delayed protective stop.
Stop trigger-to-child timestamp difference is 1 ms, and the exit fill is actually
0.07828 USDT better than the owned trigger price. The local observation arrived
14.340 seconds after the trigger; that is not an exchange execution delay.
The original source's economic advantage remains unproved. This one loss does
not establish a unique cause, economic cure, or justification for threshold fitting.

## Exact identity and source

- Candidate: `0f9dff95c932bc9df64dcbcae23c7e8fdb6e3eb295d390fe859c5e319463d29f`.
- Distinct from the earlier profitable GTC position; that winner is retained.
- Source close 2026-10-18 14:04:59.999 UTC, route `CLOSED_5M_BREAKOUT`.
- Previous-hour frozen lower range 0.25232; signal reference 0.25179.
- Source stop 0.25544, source target 0.24449; original source hash/predicates
  reproduced from exactly one archived record with raw byte pointer/checksum.
- Positive source scan 26,236,443 bytes, below existing 32 MiB owner budget;
  no whole archive/index replay or increased cap.
- Quote age at claim 1,282 ms and at exchange entry 1,566 ms; signal-close to
  fill 7,247 ms. No proof these timing values caused the loss.

## Orders, quantity and cash

| Item | Verified value |
| --- | --- |
| Entry | SELL LIMIT IOC 267169119, 391.4 at 0.2519000, 14:05:07.246 UTC |
| Initial stop | BUY reduceOnly MARK_PRICE 0.2554, Algo 1000000245516310 |
| Initial TP | BUY reduceOnly MARK_PRICE 0.2445, Algo 1000000245516318 |
| Initial protection creation | SL 1,489 ms / TP 1,802 ms after entry |
| Stop trigger | 14:07:06.066 UTC |
| Exit child | BUY reduceOnly MARKET 267170167, 391.4 at 0.2552000, 14:07:06.067 UTC |
| Gross | -1.29162000 USDT |
| Fees | 0.07939157 USDT |
| Net, excluding funding | -1.37101157 USDT |

Initial bracket identity and quantities match; terminal Algo client ID links to
the owned exit child, actualPrice and actualQty match that fill. Full saved
response is retained without audit errors. Ledger closure_ready/flat/full quantity
and canonical cash parity are verified. No execution incident is recorded.

## Price-path limit, not a fabricated diagnosis

The position closed before the next 5m candle closed. Therefore there are **zero
pre-exit closed-5m observations**: base reentry, closed-candle stop crossing and
target crossing are UNKNOWN, not false. The entry/exit-straddling candle's later
extrema were not used. No new tick/Mark/API request was made. Public Last versus
Demo Mark intrabar alignment is not established by this packet.

## Verification and unchanged authority

Local command: `python -m tools.review_successor_gtc_stop_20261018 --analyze`.
Existing source/path regression: 10 passed. Exact saved terminal comparisons use
Decimal arithmetic and require identity, side, reduceOnly, full quantity, price
and timestamp ordering; synthetic tests are not profitability evidence.

Manager actual PID1264621 remains live at the same epoch1792325588578;
capture14:58:48 UTC shows ACTIVE_DEMO/ordersON,43owners=40CLOSED/0FILLED/
3EXPIRED_UNSENT, canonical parity and amended code/financial pins verified.
Prospective reader14:58:58UTC ACCRUING/fresh918ms; its two previously approved
audit-file hash drift flags remain visible, original seal unchanged.

No production code/config/order/restart/gate/Collector change or new exchange
request. Research-only helper/report/evidence were added. Preserve all prior
winners, incidents and unknown outcomes. Goal remains OPEN, sealed observation
window and 26 October reporting unchanged; no deferred clean-start yet.

Evidence:
`data_lake/research/successor_gtc_stop_20261018_v1/` and
`data_lake/research/successor_exit_full_response_20261018_v1/heartbeat_20261018T1458_analysis_v1.json`.

- Full heartbeat capture SHA256: `0d8d95bb431562fe02d2865f192b91b9be59154f417c28afb39547a55fbfa796`.
- Exact GTC subset capture SHA256: `0343f8769b93bee1aff5563c6bf9d3c46b219abfbedbc80bfa440b2dd76142fb`.
