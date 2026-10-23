# CPC Long stop-wave diagnosis — 2026-09-23

Authority: read-only research. Runtime and execution authority: none.

The canonical close ledger contains eleven Long stops from BLESSUSDT through
JCTUSDT. Immediately preceding them, the latest eleven winning Longs produced
`+23.41914542 USDT`; the stop group produced `-15.92944936 USDT`.

| Cohort | N | Mean RSI14 | Median RSI14 | Mean EMA/ATR extension | Mean acceleration | Mean 4h return | Mean 12h return |
|---|---:|---:|---:|---:|---:|---:|---:|
| Prior winners | 11 | 70.52 | 71.53 | 2.12 | +0.02132 | 4.69% | 7.04% |
| Stop wave | 11 | 76.81 | 85.05 | 2.88 | -0.00275 | 8.50% | 11.93% |
| Winners during wave | 5 | 72.15 | 73.61 | 2.58 | +0.01557 | 4.19% | 6.37% |

The evidence supports a mature-impulse problem rather than slow execution.
The selector continued choosing relative leaders after their absolute move had
become substantially larger and acceleration had deteriorated.

The conservative route-demotion conjunction documented in
`ADR-CPC-LONG-MATURE-IMPULSE-003.md` flagged 7 losses and 0 wins among 38
natural post-policy Longs. This is an in-sample engineering safeguard result,
not economic proof. Forward Demo outcomes remain required.

Machine-readable evidence:
`research_lab/reports/cpc_long_stop_wave_20260923.json`.
