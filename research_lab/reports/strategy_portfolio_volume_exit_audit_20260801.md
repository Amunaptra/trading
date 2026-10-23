# Strategy Portfolio Volume / Exit Audit - 2026-08-01

Authority: read-only live runtime, canonical V4 closed ledger and Binance
public read endpoints. No runtime/config/exchange write was made.

## Window

- Start: `2026-07-31 00:00 +03` (`2026-07-30 21:00 UTC`)
- End: `2026-08-01 11:20 +03` approximately
- Canonicalized unique closed trades: `41`
- Net PnL: `-22.3383 USDT`
- Gross realized PnL: `-17.6133 USDT`
- Commission: `4.7955 USDT`
- Winners / losers: `9 / 32`

## Engine Results

| Engine | N | W/L | Net USDT | Peak-PnL sum |
|---|---:|---:|---:|---:|
| regime_transition_impulse_15m | 31 | 8/23 | -10.1963 | 31.1098 |
| breakout_acceptance_continuation_1h | 6 | 1/5 | -3.7087 | 4.1754 |
| sweep_reclaim_fvg_1h | 4 | 0/4 | -8.4333 | 3.4441 |
| breakout_failure_range_reversal_1h | 0 | 0/0 | 0 | 0 |

## Excursion / Exit Findings

- `32/41` trades had a positive tracked MFE; `23/32` still closed net-negative.
- Positive-MFE cohort: peak sum `40.616 USDT`, final net `-9.961 USDT`.
- Peak `>=3R`: `3/3` winners, peak sum `17.23`, final net `11.37`.
- Peak `>=2R`: `5/5` winners, peak sum `24.09`, final net `15.26`.
- Peak `<0R`: `9` trades, net `-12.38`.
- Peak `[0,0.8R)`: `21` trades, `1/20` W/L, net `-25.63`.
- Peak `[0.8R,1R)`: `3` trades, net `-0.32` after fees.
- Examples matching operator observation:
  - SOONUSDT peak `7.781` -> net `5.301`.
  - DEXEUSDT peak `5.710` -> net `3.637`.
  - 1000PEPEUSDT peak `3.151` -> net `1.384`.
- The large-PnL trail captures roughly 64-68% in these examples. The larger
  loss source is the 30 trades that never reached the impulse policy's
  `0.8R` first activation, not only post-activation giveback.
- One early HYPE trade has incomplete MFE observation; all other rows report
  complete excursion observation.

## Candle Volume Findings

- Universe ranking is from live Binance public 24h ticker data.
- Strategy OHLCV and submit quote cache are currently Binance Futures Demo
  REST (`demo_rest_polling`, `demo-fapi.binance.com`).
- The sources are not volume-comparable. Across 78 matched selected symbols:
  - live 24h quote-volume median: `37.33M USDT`;
  - demo last-hour quote-volume median: `28.77M USDT`;
  - demo/live ratios range from below `0.1%` to above `600%`.
- `16/78` symbols have median closed 5m demo candle turnover below
  `10k USDT`; `21/78` are below `50k USDT`.
- Examples: ONDO median 5m demo turnover `4.3k` vs live 24h `69.46M`;
  LTC `3.6k` vs `37.84M`; XLM `3.3k` vs `37.33M`.
- Impulse uses relative demo `volume_ratio >=1.5`, without an absolute
  signal-candle turnover floor. Ratios in closed trades reached implausible
  values (`1,273x`, `8,646x`, `19,168x`, `1,121,094x`) because the demo
  baseline can be nearly empty.
- Covered impulse trades: winners' median signal-candle demo turnover was
  `22.15M`; losers' median was `12.47M`. This is diagnostic only, not a
  promotion-ready threshold, but it supports the continuation-liquidity
  concern.

## Engine Suppression Finding

- Unique plans: `122`: impulse `101`, continuation `15`, sweep `6`, failure
  reversal `0`.
- Every core symbol is still evaluated by all four engines. Only two current
  `impulse_extra` symbols are evaluated exclusively by impulse.
- V4 ever-candidate coverage: sweep `6/6`, continuation `13/15`, impulse
  `81/101`.
- No cross-engine same-symbol/same-event overlap was observed. Seven overlap
  groups were repeated plans from the same engine.
- Max observed concurrent positions was `6`, below the configured slot cap
  `10`; no slot-related submit failure was recorded.
- Current five open positions are all impulse. Therefore direct mechanical
  suppression is not evidenced, but impulse dominates plan flow, fills,
  portfolio exposure and PnL. It can become an indirect slot suppressor if it
  reaches ten concurrent positions.

## Verdict / Next Decision

1. Candle-volume concern: `CONFIRMED`, caused mainly by mixed live-universe
   versus demo-OHLCV volume semantics.
2. Profit giveback concern: `PARTLY CONFIRMED`; large winners are trailing as
   designed, while most losses fail before first activation.
3. Engine suppression: `NO DIRECT SUPPRESSION EVIDENCE`; strong indirect
   portfolio domination is confirmed.

Before changing thresholds, freeze a source contract decision: keep demo
OHLCV and add a point-in-time live-public continuation-liquidity confirmation,
or move signal-market data to live public while keeping all order execution on
Binance Demo. Do not tune an absolute threshold against demo volume units.

Restore point:
`/mnt/usbbackup/trading_restore_points/20260801_1120_strategy_volume_exit_audit_prechange`

Signed: OpenAI Codex - READ_ONLY_VOLUME_EXIT_PORTFOLIO_AUDIT
