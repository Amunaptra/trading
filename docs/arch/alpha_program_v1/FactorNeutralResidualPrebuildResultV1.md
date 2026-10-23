# Factor-Neutral Residual Prebuild Result V1

Status: **FALSIFIED_LOCAL_RELATIVE_VALUE**  
Hypothesis: `HYP-FACTOR-NEUTRAL-RESIDUAL-0006-V0`  
Partition: sealed Development `[2025-02-01, 2025-12-26)` only  
Runtime authority: `NONE`

## Frozen execution

The candidate specification was sealed before outcomes were observed:

- spec SHA-256:
  `2d8f6cc51866c602a749fab55a89a10bf7dd906a2d86d7dde5f02666785ebde2`;
- prebuild registry SHA-256:
  `eb4aa4036819e7a49a037ee34261a7ce547cec394d6a5782c94848f5378b3109`;
- one authorized outcome run;
- no threshold, beta window, side, exit, cost or symbol change;
- Validation and Holdout were not read.

## Result

| Metric | Result |
|---|---:|
| Non-overlapping episodes | 744 |
| Symbols with at least 20 episodes | 9/9 |
| Gross expectancy | +19.5829 bps |
| Mean deterministic multi-leg fee floor | 25.4457 bps |
| NET_BASE expectancy | -46.3807 bps |
| NET_STRESS expectancy | -79.4601 bps |
| NET_BASE whole-week bootstrap 95% lower bound | -60.9034 bps |
| Symbols with positive NET_BASE expectancy | 0/9 |
| Median beta | 1.6355 |
| Median gross exposure per 1.0 alt notional | 2.6355 |
| Median holding time | 6h |

Sample gates passed, but every economic and confidence gate failed. The gross
effect does not clear even the frozen multi-leg fee floor before spread,
slippage and funding. Every altcoin has negative NET_BASE expectancy.

## Decision

This is not a near miss and does not proceed to Validation. The local mechanism
status is `FALSIFIED_LOCAL` with qualifier `FAILED_MULTILEG_ECONOMICS`.

Forbidden reopen paths:

- changing the 2-sigma threshold;
- changing the 60-day beta or z window;
- sign reversal;
- dropping losing symbols;
- adding a TP/SL sibling;
- reading Validation or Holdout.

Reopen requires the already-frozen condition: a point-in-time universe or at
least 12 genuinely new months, without tuning against this Development result.

## Integrity evidence

- Result payload SHA-256:
  `a3daccfd6ed6dc7090ff626401980717426df0d4ebf75db94ccf361b7517ea0a`.
- Result file SHA-256:
  `9653dddadf576e8cd1431b49ded0845ea707a04ffdcf546665367e709cf9b52d`.
- Payload hash recomputation: PASS.
- Episode overlap count: 0.
- Validation read: false.
- Holdout read: false.
- All-symbol NET_BASE negative: true.

Collector, Feature Engine, MarketContext, allocator, V4, services, config and
exchange state were not changed. Rollback removes only the isolated candidate
specifications, replay/test, result and outcome registry; no runtime restart is
required.
