# Non-Impulse Strategy Closure Audit - 2026-08-02

## Boundary

- Truth source: canonical V4 `closed_trades.jsonl`, joined to
  `order_intents.jsonl` by `execution_identity`.
- Included current strategy identities:
  `breakout_acceptance_continuation_v1`,
  `breakout_failure_range_reversal_v1`, and `sweep_reclaim_fvg_v2`.
- Excluded: `regime_transition_impulse_15m_v1`, LLM, Shadow, and legacy
  Signal engines without a current Strategy identity.
- Open positions are not counted as closed outcomes.

## Aggregate - Mixed Historical Cohort

- Closed trades: 21; W/L: 5/16.
- Gross PnL: -7.044277 USDT.
- Commission: 2.659138 USDT; attributed funding: +0.026575 USDT.
- Net PnL: -9.676840 USDT; expectancy: -0.460802 USDT/trade.
- Net profit factor: 0.4795.
- Median peak/MAE: +0.3902R / -0.8754R.
- Twelve trades saw positive peak excursion and still closed net-negative.
  No trade that reached 0.8R later closed net-negative, so the dominant loss
  is failure to reach trail activation, not post-activation giveback.

This aggregate is not a verdict on the current runtime. Nineteen of the 21
closures predate the source or strategy repair now in production.

## Cohort Separation

### Continuation before public-signal contract

- Source: collector Demo signal and Demo execution.
- n=14; W/L=2/12.
- Gross -5.192012; net -6.810751 USDT; PF 0.3295.
- Nine trades saw positive peak excursion and still lost net.
- Verdict: rejected historical source/entry cohort. It must not be pooled with
  the current public-signal/Demo-execution contract.

### Continuation after public-signal contract

- Source: Binance Futures public closed bars, rebased to Binance Demo at
  submit.
- n=2; W/L=2/0; both are 1000PEPEUSDT long and therefore not independent.
- Gross +4.885305; commission 0.322199; funding -0.020179;
  net +4.542926 USDT.
- Peak R: 3.0143 and 1.9437; MAE: -0.8051R and -0.4489R.
- Net capture versus summed positive peak PnL: 55.25%.
- Verdict: promising runtime acceptance evidence, insufficient performance
  capacity. No tuning, promotion, or sizing conclusion is allowed from two
  same-symbol wins.

### Sweep/FVG

- n=4; W/L=0/4; gross -7.824350; net -8.433339 USDT; PF 0.
- All four closures occurred before the 2026-07-31 10:24 +03 authority,
  sizing, MFE, and entry ownership root repair.
- Verdict: historical implementation failed. Current post-repair
  `sweep_reclaim_fvg_v2` has zero closed-trade capacity and remains
  unadjudicated.

### Breakout failure/range reversal

- n=1; BOMEUSDT short; gross +1.086780; net +1.024324 USDT.
- The trade predates the public-signal contract.
- Verdict: insufficient capacity. Current public-source failure engine has
  zero closures.

## Exit Diagnosis

- Current-engine mixed history: 5 profit-lock closes and 16 stops.
- Continuation: 4 profit-lock, 12 stop. Historical collector cohort generated
  most losses before 0.8R activation.
- Public continuation: both trades reached activation and closed profitable.
- Sweep historical cohort: all four stopped; three had positive excursion but
  none reached 0.8R.
- Fixed TP is not supported by this evidence. Entry/source quality dominates
  losses below activation; the two current-source winners show the trail can
  retain meaningful net profit after activation.

## Current Runtime Decision

- Do not disable or retune continuation, failure, or sweep from this mixed
  history.
- Continue the current source contracts unchanged.
- Evaluate only post-contract closures going forward:
  - continuation/failure after 2026-08-02 01:16 +03;
  - sweep after 2026-07-31 10:24 +03.
- Keep engine-level reporting split by `market_data_contract` and repair
  boundary. Never pool pre-repair trades into the current verdict.
- Current open ADAUSDT continuation position is `PROTECTED_OPEN` and is not
  included in closure economics.

Verdict: `CURRENT_NON_IMPULSE_ENGINES_INSUFFICIENT_POST_REPAIR_CAPACITY`.

