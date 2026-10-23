# Weekly relative-strength source research V1

Date:2026-10-16. Status:PREBUILD_RESEARCH_ONLY. Execution authority:NONE.
Authority: operator approved development of a new economically motivated source
after the existing successor investigation found no durable economic repair.
Existing motor, Collector, V4 authority, risk limits and Demo orders are unchanged.
This document does not authorize a new service, Shadow lane or live portfolio.

## Economic hypothesis, not a renamed five-minute breakout

Hypothesis: relative performance across liquid coins can persist over the next
week because market participants adjust positions/information at different
speeds. The adjustment explanation is a hypothesis, not an identified causal
fact or a guarantee. The primary quantity is the subsequent return spread
between prior winners and losers, rather than a local price-level crossing.

Primary source: Liu, Tsyvinski and Wu, Common Risk Factors in Cryptocurrency,
2019 working paper, subsequently published in Journal of Finance2022:
https://www.nber.org/papers/w25882
Author-hosted PDF:
https://economics.yale.edu/sites/default/files/2022-10/LiuTsyvinskiWu2019%20COMMON%20RISK%20FACTORS.pdf
Section3.2 studies weekly rebalanced long-short quintiles sorted on prior
one-to-four-week returns; Table4 uses value-weighted portfolios. The historical
CoinMarketCap universe includes inactive coins and a market-cap eligibility
rule. It is NOT a Binance futures strategy with executable net-cost evidence.
Do not copy its headline returns into our expected performance.

## Prior-work exclusion map

- Funding carry is NOT a new candidate. ScopeV1 and the Round3 review already
  contain economic/implementation screens. Do not rebuild it under a new name.
  Its old200USDT capital-floor argument is not a current binding constraint.
- AlphaDiscoveryV1 already studied intraday relative-strength feature families:
  15m/1h/4h decisions,4/12/24-bar features,4-bar forward label and top1 selection.
  This candidate is not a remeasurement or threshold modification of that lane.
- The Drogen/Hoffstein/Otte weekly spot source was previously marked execution-
  incompatible. This new Binance adaptation must not claim that that decision
  has been overturned. Multi-position authority does not solve basket lifecycle.
- Native closed5m breakouts, hour-reference replacements, impulse age, retests,
  inverse/failure entries and fitted context predictors are not changed here.
- A weekly formation/holding cross-section is a distinct test unit, but remains
  within the broad momentum family. Do NOT call the family entirely untested.

## One frozen primary measurement

This is an independently specified Binance adaptation, NOT paper replication.
No alternative lookback/holding periods, top-k searches or post-hoc sign flip.

1. Decision: Monday00:00UTC, using only the preceding168 closed hourly bars.
2. Observable pool: all historical lake symbols with an unambiguous, contiguous
   formation week plus the preceding boundary close (169 hourly closes for168
   hourly return intervals). Do not start from today's active membership or require that
   a selected name survives the following week.
3. Liquidity pool: largest25 by preceding-week USDT quote-volume sum. This is
   a declared investability adaptation, not the paper's market-cap rule.
   If fewer than25 are observable, retain the date as insufficient coverage.
4. Score: C(t-1ms)/C(t-7days-1ms)-1 over that same prior week; exact ties broken
   deterministically by symbol. All-equal scores mean NO_MEASURABLE_SELECTION.
5. Basket: strongest5 long, weakest5 short, equal quote weights on each leg.
   Ten slots derives from the current operator ceiling; it is not optimized.
   This is dollar-neutral at inception, not beta-neutral or risk-free.
6. Historical valuation: entry at01:00UTC on the decision Monday, after a declared
   one-hour information/processing interval; close seven days later at01:00UTC.
   Open prices are valuation proxies, not guaranteed fills. No financial order.
7. Membership uses prior information only. Missing selected-leg future prices,
   delisting or conflicting observations stay UNKNOWN; do not drop losers or
   silently renormalize survivors. Exact coverage losses must be reported.
8. Measurement includes all scheduled dates under the available declared
   coverage, not only weeks that produce attractive spreads.

The primary prebuild question is whether the ranking contains a net-cost
return spread in the observed instrument domain. Positive gross returns alone
are insufficient. This is not a finished trade engine or order-plan contract.

## Cost, evidence and failure boundaries

- Source lake provenance must be established: public vs Demo, instrument type,
  timestamp units, month coverage, duplicate keys and collector lineage.
- Historical funding is signed and cadence-aware at every observed settlement.
  Do not multiply a last rate by an assumed8h cadence or infer a future rate.
  Funding cash requires position quantity and settlement Mark; hourly trade-
  price substitutes must be labeled proxies, never exact realized cash.
- Entry/exit fees apply to every traded leg. Spread, slippage, actual settlement
  price coverage and capacity must be exposed, not assumed zero. No maker,
  fee-tier discount or leverage-created alpha assumption.
- Primary measurement liquidates and reopens every weekly basket, including
  repeated names. Charge both fills; no post-hoc overlap netting or optimized
  turnover. This is a conservative declared adaptation, not paper replication.
- The lake is not automatically complete historical listing membership. A
  positive result on current-survivor or coverage-biased data cannot qualify a
  source. A negative restricted result is not universal falsification either.
- Previously researched historical data is not pristine holdout simply because
  this exact weekly rule was not previously run. Final validation requires
  independent chronological observations and no outcome-driven retuning.
- No invented200USDT total-capital floor or fixed cash stop risk is introduced.
  Any quote normalization is measurement scaling, not an order size command.

## Stopping and evaluation decision

Readiness first, returns second. No engine/harness before source/data/cost
ambiguities are resolved. One primary rule; an unfavorable result is not rescued
with a2/3/4-week variant, narrower pool, side veto or changed stop/target.
Do not infer significance from ten correlated legs: the portfolio week is the
evaluation unit. Small week count, concentration, missing outcomes and stressed
costs can leave the source unqualified even if its mean is positive.

## Explicit execution gaps — must not be silently borrowed from V4

The published factor portfolio does not specify our exchange protective SL/TP,
isolated5–20x liquidation safety or current absolute-USDT profit-lock behavior.
These change payoffs. Before any executable candidate or Demo integration:

- define the complete protective stop, scheduled exit/target and lock policy;
- evaluate that whole policy, not retrofit a positive unprotected factor result;
- define basket parent/leg ownership, risk, capacity and partial-leg failure;
- preserve max10 positions and max100USDT per-position ceiling; no unilateral
  leverage, capital allocation, stop-risk amount or live configuration changes;
- validate actual current exchange-compatible fills and protection.

Until then, research output is not a signal and cannot be routed to V4.

## First deliverable and rollback

One bounded read-only inventory of existing hourly/funding Parquet and original
source provenance, with exact feasible weekly coverage. No new downloads or
Collector calls in this step. If not measurable, record the precise gap rather
than building another engine around missing evidence. Cold files can be removed
without changing the live system; ops documentation uses backed-up publication.
