## V4 Clean-Start Decision Report

- Reset marker: `2026-06-15T05:32:13.615808+00:00`
- Source: live server `/srv/ai-server/trading/execution_layer_v4/runtime/closed_trades.jsonl`
- Report created: `2026-06-15`

### Summary

- Closed rows after reset: `20`
- Biggest drag engine: `intraday_long_15m`
- Best engine in this sample: `swing_long_4h`
- Main loss shape: `stop`

### Engine Breakdown

| Engine | Count | Win Rate | Net PnL USDT | Gross PnL USDT | Fee USDT | Outcomes |
|---|---:|---:|---:|---:|---:|---|
| intraday_long_15m | 8 | 37.50% | -1.331917 | -0.543730 | 0.788187 | stop:4, profit_lock:3, be_stop:1 |
| intraday_short_15m | 7 | 42.86% | -0.446884 | 0.201680 | 0.648563 | stop:4, profit_lock:3 |
| swing_long_4h | 5 | 40.00% | +2.178947 | +2.778450 | 0.599503 | profit_lock_fee_loss:2, stop:1, profit_lock:1, tp1:1 |

### Outcome Breakdown

| Outcome | Count | Net PnL USDT | Gross PnL USDT | Fee USDT |
|---|---:|---:|---:|---:|
| stop | 9 | -9.078854 | -8.155010 | 0.923843 |
| profit_lock_fee_loss | 2 | -2.743254 | -2.493620 | 0.249634 |
| be_stop | 1 | -0.170328 | -0.090600 | 0.079728 |
| profit_lock | 7 | +5.352046 | +6.031230 | 0.679184 |
| tp1 | 1 | +7.040537 | +7.144400 | 0.103863 |

### Worst Escapes Over 1 USDT

| Symbol | Engine | Outcome | Net PnL USDT | Gross PnL USDT | Fee USDT | Closed At |
|---|---|---|---:|---:|---:|---|
| USELESSUSDT | swing_long_4h | stop | -2.984977 | -2.839500 | 0.145477 | 2026-06-15T17:06:24.432000+00:00 |
| PYTHUSDT | swing_long_4h | profit_lock_fee_loss | -1.409271 | -1.259700 | 0.149571 | 2026-06-15T17:07:44.087000+00:00 |
| FHEUSDT | swing_long_4h | profit_lock_fee_loss | -1.333983 | -1.233920 | 0.100063 | 2026-06-15T13:26:56.091000+00:00 |
| JUPUSDT | intraday_long_15m | stop | -1.101699 | -1.002000 | 0.099699 | 2026-06-15T16:15:10.092000+00:00 |
| PIPPINUSDT | intraday_long_15m | stop | -1.017658 | -0.917820 | 0.099838 | 2026-06-15T14:47:20.091000+00:00 |

### Key Finding

The live config was not actually running a simple top-level `loss_stop_lock` block. The active path is nested under:

- `profit_lock_mirror.loss_stop_lock`

At the same time, live `stop_protection_mode` is:

- `exact_shadow_plan_sl_tp_plus_profit_lock_only`

This mode preserves exact shadow initial SL/TP and explicitly disables these tightening layers as initial protection logic:

- `max_loss_cap`
- `negative_stop_cap_experiment`
- `entry_quality_risk_penalty`

So the 1 USDT expectation was not being enforced as a hard initial stop cap. It only existed as a later-stage loss-side stop update inside the profit-lock mirror flow.

### Live Adjustment Applied

On the live server, the following was tightened inside `profit_lock_mirror.loss_stop_lock`:

- `trigger_loss_usdt`: `0.90` -> `0.80`
- `lock_loss_usdt`: `1.50` -> `1.00`

Backup created on server:

- `/srv/ai-server/trading/execution_layer_v4/config/settings.json.bak_losslock_1usdt_20260615T181311Z`

### Interpretation

This keeps the exact shadow plan entry/initial protection philosophy, but tells the profit-lock mirror to pull loss-side protection earlier and closer. It does **not** guarantee zero breaches beyond 1 USDT during violent moves or exchange-side execution gaps, but it should reduce ordinary drift into 2 to 4 USDT losses.
