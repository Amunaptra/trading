# Strategy Exit Counterfactual V1

- Mode: `READ_ONLY_NO_EXCHANGE_WRITE`
- Promotion: `NOT_PROMOTION_ELIGIBLE`
- Cohort: `2026-07-30T21:00:00+00:00`; fixed horizon `12h`
- Included trades: `24`; exclusions: `26`

| Model | n | Net USDT | Exp/trade | PF | Win rate | Giveback | Paired delta vs current |
|---|---:|---:|---:|---:|---:|---:|---:|
| current_trail | 24 | -11.1600 | -0.4650 | 0.602 | 37.5% | 40.4178 | +0.0000 |
| fixed_tp1_full | 24 | -16.0437 | -0.6685 | 0.483 | 29.2% | 30.5996 | -4.8837 |
| hybrid_tp1_25_tight_runner | 24 | -7.1857 | -0.2994 | 0.744 | 37.5% | 39.1669 | +3.9743 |
| tight_trail_no_tp | 24 | -5.0140 | -0.2089 | 0.821 | 37.5% | 36.9953 | +6.1460 |

## Interpretation Limits

- OHLC replay skips the partial entry bar and uses stop-first ordering for same-bar collisions.
- Costs use each sealed plan's conservative round-trip percentage plus a fixed 0.10 USDT funding buffer.
- Results are research evidence only and cannot authorize V4 or capital changes.
