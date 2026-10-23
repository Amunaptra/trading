# Strategy Exit Counterfactual V1

- Mode: `READ_ONLY_NO_EXCHANGE_WRITE`
- Promotion: `NOT_PROMOTION_ELIGIBLE`
- Cohort: `2026-07-30T21:00:00+00:00`; fixed horizon `8h`
- Included trades: `38`; exclusions: `12`

| Model | n | Net USDT | Exp/trade | PF | Win rate | Giveback | Paired delta vs current |
|---|---:|---:|---:|---:|---:|---:|---:|
| current_trail | 38 | -22.4614 | -0.5911 | 0.465 | 36.8% | 55.9472 | +0.0000 |
| fixed_tp1_full | 38 | -30.5475 | -0.8039 | 0.368 | 26.3% | 48.1701 | -8.0861 |
| hybrid_tp1_25_tight_runner | 38 | -17.8040 | -0.4685 | 0.576 | 36.8% | 54.0132 | +4.6574 |
| tight_trail_no_tp | 38 | -15.4098 | -0.4055 | 0.633 | 36.8% | 51.6190 | +7.0516 |

## Interpretation Limits

- OHLC replay skips the partial entry bar and uses stop-first ordering for same-bar collisions.
- Costs use each sealed plan's conservative round-trip percentage plus a fixed 0.10 USDT funding buffer.
- Results are research evidence only and cannot authorize V4 or capital changes.
