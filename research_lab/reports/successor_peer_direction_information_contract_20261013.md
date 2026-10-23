# One fixed cross-coin information ablation — NOT a trading policy

Classic generic-method discussion via Brave extension approved only the distinct
information question, NOT a source strategy, entry/exit, V4 or live change.
Prior context_expectancy_v1 uses twelve own-asset price/risk features; conditional
flow/price-impact/path-probability probes use own-asset flow/response/risk only.
Their inspected feature vectors do NOT include contemporaneous peer-market data.
This is a different information input and UNSELECTED retained522 population,
not a repeated native-conditioned first-cross model. This scope comparison does
not claim all prior project strategies lacked cross-coin context.

Use the already sealed a4d35e7f archive: all522 retained symbols, all87 aligned
closed5m snapshots, all45414 original receipts. This previously inspected short
history is discovery/regression, NOT untouched economic validation or as-of
global-universe reconstruction. No new feeds/requests, phase/SL/TP changes.

Target: sign of the asset's NEXT closed5m close-to-close return, classes DOWN/
UNCHANGED/UP. One-step classification is NOT a holding horizon or trade exit.
Baseline own-only context: signs of previous and current own5m returns, with
asset-specific expanding counts. Added input: sign of leave-ONE-asset-out median
log return at the SAME close among all other frozen members. No beta, volatility
standardization, asset selection, threshold, coin exclusion or parameter search.
This is common market direction, NOT an idiosyncratic/beta-adjusted residual.

Same transparent categorical estimator for BOTH arms: three-class empirical
counts plus fixed1/2 per class, probability (count+1/2)/(total+3/2). Asset-specific
tables; baseline key=(own_prev,own_current), augmented key adds(peer_direction).
No fitted optimizer, shared cross-coin outcome pooling, penalty or alternate
learner search. Half-count is one frozen smoothing choice, not a proven-optimal
model or a calibrated Bayesian posterior under dependent market observations.

Update ALL matured prior predictions BEFORE issuing the current snapshot's
predictions. Feature availability = latest actual current cohort receipt. If
next target close is already visible by that issue clock, retain as UNKNOWN;
never train/score it. All current-member receipts must be original closed Public
and available; gaps, conflicts, missing member or receipt rewind are explicit.
Never let this timestamp check invent a fill or a 15s entry permission.
First two snapshots lack two own returns: retain WARMUP; last prediction remains
RIGHT_CENSORED without a future observation. Zero price change is a valid class.
Prediction count vectors are immutable copies, not references later updated.

Paired multiclass log-loss and Brier on EXACT SAME known labels; keep per-close
summaries to preserve cross-coin clustering. Retain every source observation and
every forecast/unknown. Report per-class denominators; do not present43848-ish
coin observations as independent trials. One date/short span: no reliable
confidence interval, no unseen-alpha claim. Costs are NOT charged to probability
scores and no PnL/payoff is forecast: economic direction/SL/TP/hedge/cost policy
remains unspecified. Better score != positive net returns.

Stop rule: run this ONE specification once. If augmented scores fail to improve,
no evidence for THIS input/representation/estimator; no reference/learner/window/
threshold tuning on this archive. Positive discovery scores alone finish only
this comparison and DO NOT authorize trading or an automatic experiment chain.
Never infer that all OHLCV information or all strategies are impossible.

Required tests: exact leave-one-out median, asset-self exclusion, real zero-class,
future-target mutation cannot change earlier forecast, same-frame symbol order
cannot affect counts, late previsible target UNKNOWN, copied counts/restart,
missing member/gap/conflict rejection, fractions sum1, paired denominator and
right censoring retained. Windows/NAS all forecast identities/counts/labels must
match; floating score parity may differ only <=1e-12 (not financial arithmetic).

AuthorityNONE, tools/cold artifacts only. No current signal/V4/Collector/config/
service/order change. Rollback discard cold package; source economic cure OPEN.
