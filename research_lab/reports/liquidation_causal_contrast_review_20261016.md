# Liquidation quantity/flow contrast — measured, not promotion eligible

2026-10-16. Research only; existing full-universe motor, V4, configuration,
Collector, source services and financial orders unchanged.

## Result and decision

The preregistered primary context distinguishes quantity from value, but does
NOT establish a cost-covering long entry. Do not build/promote an executor,
change a live entry gate, invert the signal, choose a winning subgroup, or move
the primary horizon after seeing these outcomes. The economic root-remedy goal
remains open; this study is not a repair of the current motor's losing trades.

The primary NET_Q_DOWN/FLOW_DECLINED group has56 contexts:1h mean price move
+5.09059bp (+0.05091%), median-1.58665bp,27/56 positive before friction.
The18 VALUE_ONLY_DOWN/FLOW_DECLINED controls average-26.46593bp, median-16.14112bp,
7/18 positive. Difference+31.55652bp is descriptive, NOT a causal effect estimate
or independent-trade significance test. Groups are not matched/randomized.

| Group / horizon | n | Price mean bp | After5bp/side | After10bp/side | After20bp/side |
|---|---:|---:|---:|---:|---:|
| Quantity down + flow declined,1h PRIMARY |56|5.09059|-4.91196|-14.91450|-34.91959|
| Value-only down + flow declined,1h CONTROL |18|-26.46593|-36.45270|-46.43947|-66.41300|
| Quantity down + flow declined,4h secondary |56|-9.90707|-19.90212|-29.89717|-49.88726|
| Value-only down + flow declined,4h secondary |18|28.59647|18.58217|8.56788|-11.46072|

These are normalized reference-price outcomes, NOT trade PnL, leverage/margin
returns or a feasible portfolio. Hypothetical all-in friction scenarios charge
entry and actual proxy exit notional. Funding completeness is UNVERIFIED;
the columns are PRICE-MINUS-FRICTION, not fully net results. Observed funding
cash in the primary1h group averages-0.01733bp and is recorded separately.

## Sealed design and source chain

Protocol:docs/arch/alpha_program_v1/LiquidationCausalContrastPreanalysisV1.md,
SHA256 ff42d9a3b99825b5303927a17b84420bb668e70326dd2e8cfbd3408739e74524.
Original BTC/ETH population; prior30-calendar-day observed-history rank, q95,
Oct6 purge, Oct7-15 exploratory Development. No pristine holdout claim.
Assessment t+35m, reference t+40m. Exact OI quantity references t/t+15m received
by assessment; one subsequent15m sampled SELL-flow window. Partial-history rank
is descriptive; production V1's consecutive-history eligibility is NOT changed.
Coverage publication bounded by the next fsynced ledger record's clock; this
is source-availability evidence, not V4 execution latency or a complete tape.

All1728 intervals retained:1585 not-tail,123 observed-tail,16 unknown-source,
4 censored-assessment. All123 tails are retained in both outcome horizons:
243 price-observed context/horizons and3 censored. Full other/unknown strata and
UTC-day summaries are in the machine-readable result; no winning subset hidden.
The OI-unknown group has positive observed price outcomes but only9 price-known
1h contexts; its missingness is not an entry signal and cannot be promoted.

18 official daily5m archives,36 public-CDN requests; zero trading/exchange API
requests. Every archive is pinned to its official checksum,288 rows/day.
OI source index reuses the prior verified readiness pack; only24,000,449 target
bytes dereferenced, not another5.4GB scan. Facts were produced before price
outcomes were read. Facts implementation hash:
e9cadc28239e183b64b5e2c313989a496fa280861854a2d0b08a3a8a2a5f0337.

Funding: closed receipt partitions throughOct15; BTC136 and ETH136 rows, each
symbol's envelope hash/predecessor/sequence chain from genesis verified. All
recorded regular-settlement Mark/rate pairs are finite/nonconflicting. The
capture does not itself prove a complete settlement schedule. Missing coverage
is NOT zero-filled; fully_net remains null for every context. Observed cash is
only an accounting component, never proof of complete net profitability.

## Clustering and limits

Primary56 contexts span8 UTC days, not56 independent trades. Three Oct13
contexts average+103.65bp while the full primary mean is only+5.09bp. At5bp/side,
only3 of8 populated daily means are positive; no stable-day claim is warranted.
All9 Development calendar days remain in the cohort; empty Oct10 is not removed
from the time period. Controls span7 populated days. Outcomes overlap, source
force-orders are sampled, OI endpoints can be unavailable, and this is9 days of
already-seen Development context. No SL/TP, profit-lock, capacity, margin,
liquidation, execution fill, latency or independent validation model exists.

The4h control mean is positive in some scenarios; switching to that subgroup or
horizon now would be post-outcome selection, not confirmation of the primary.
This result rejects promotion of THIS frozen context into a cost-covering entry;
it neither proves all liquidation strategies impossible nor fixes nativec9.

## Verification, artifacts and rollback

15 synthetic tests pass on Windows and NAS, covering source availability,
unknown history, quantity/value distinction, archive boundaries, price/friction
arithmetic and funding boundary semantics. Independent verifier imports no
evaluator helpers: raw CSV/float cash arithmetic matches Decimal producer on
all243 observed context/horizons, all3 friction scenarios and observed funding;
3 censored outcomes and complete cohort identity also checked.
Outcome SHA256:f253e305d933d4a0820f3eb0280f7033b025f923ce50fd58ac385c48ad53ee02.

Cold stage:/tmp/liquidation_causal_contrast_20261016.
Sealed pack:data_lake/research/liquidation_forward_measurement_v2/contrast_20261016_v1.
Local tools:build_liquidation_causal_contrast_facts.py,
acquire_liquidation_contrast_prices.py,evaluate_liquidation_causal_contrast.py,
verify_liquidation_causal_contrast_outcomes.py and their synthetic tests.
Reproduce on NAS with the sealed copies; do not rerun immutable output paths
or change the protocol after outcomes. Removing only this cold diagnostic is
the rollback; there is no service/config/runtime deployment to roll back.

<!-- OPS_HANDOFF_BEGIN -->
## 2026-10-16 — Sealed liquidation context contrast: no cost-covering entry proven

Read research_lab/reports/liquidation_causal_contrast_review_20261016.md.
Protocol frozen before outcomes;1728 intervals/123 tails, primary56 quantity-down
+flow-declined vs18 value-only controls.1h price means+5.09059/-26.46593bp;
5bp/side price-minus-friction -4.91196/-36.45270bp.4h primary negative.
Funding observed separately; completeness unverified, fully-net UNKNOWN.
18 official5m archives/36CDN calls,no exchangeAPI;15tests/host plus independent
243observed/3censored/all3cost arithmetic checks.8populated primary UTCdays,
overlapping exploratory contexts NOTtrades/holdout. No executor/gate/threshold/
side/horizon rescue or qualification. Motor/V4/settings/Collector unchanged.
Pack:data_lake/research/liquidation_forward_measurement_v2/contrast_20261016_v1.
Economic root-remedy goal OPEN. Next candidate needs distinct economic rationale
and independent evidence; do not relabel this diagnostic as a repaired strategy.
<!-- OPS_HANDOFF_END -->

<!-- OPS_CHANGELOG_BEGIN -->
## 2026-10-16 — Cold quantity/flow context outcomes measured and independently checked

Added sealed preanalysis, factual cohort producer, checksum daily5m acquisition,
Decimal outcome accounting and independent CSV/float verifier;15tests/host.
All123 tails retained,243observed/3censored context-horizons. Primary56 vs18
control;1h +5.09/-26.47bp gross, -4.91/-36.45bp after5bp/side. No cost-covering
primary entry established; funding completeness UNKNOWN, no fully-net claim.
Pinned cold pack under liquidation_forward_measurement_v2/contrast_20261016_v1.
Only new research/docs plus backed-up handoff/changelog sections published.
No motor/consumer/config/source/Collector/service/order changes. EconomicgoalOPEN.
<!-- OPS_CHANGELOG_END -->
