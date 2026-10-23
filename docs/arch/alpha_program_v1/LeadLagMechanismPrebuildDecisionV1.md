# Lead-Lag Mechanism Prebuild Decision V1

Status: `REJECT_SOURCE_ECONOMICS_EXECUTION_MISMATCH`  
Scope: read-only source/prebuild review  
Runtime authority: `NONE`

## Novelty decision

Cross-market lead-lag is economically distinct enough to pass the novelty
question. It predicts a follower from a leader's prior return rather than
ranking symbols by their contemporaneous trend, residual, volume, taker flow or
positioning. It is therefore not rejected merely as a rename of Alpha Discovery
V1.

It does not pass the prebuild gate.

## Source 1 — cryptocurrency seesaw effect

The published mechanism reports a negative lead-lag relation: returns of five
large cryptocurrencies predict the opposite next-period direction of smaller
coins. The simple timing formulation uses five-minute returns and takes the
opposite side of an equal-weight portfolio of seventeen smaller coins for the
next period.

The accessible source reports about `0.05%` average profit for that simple
timing formulation. Even if treated as a favorable gross upper bound, 5 bps is
below the Alpha Program frozen conservative round-trip cost of about 26 bps.
The cited LASSO variant is not an exact single-position rule that can be lifted
without a separate model-selection and portfolio contract.

Primary records:

- DOI: `10.1016/j.jempfin.2023.101428`
- SSRN abstract: `https://ssrn.com/abstract=3465924`

## Source 2 — open cryptocurrency Lévy lead-lag portfolio

Repository reviewed at commit:
`e02c2fbd62b8d823bbb605b6234a88a565fafee6`.

Frozen source behavior:

- daily price panel from `2017-08-17` through `2023-11-05`;
- 58 columns including Date, with 30,513 missing cells;
- 30-day rolling pairwise Lévy-area window and at least 40 available assets;
- top/bottom 20% leader/follower selection;
- follower portfolio return minus the same-day universe return, with direction
  chosen by the prior leader return;
- simultaneous market-neutral basket exposure.

The code applies no fee, spread, slippage, funding, borrow, impact, capacity or
legging cost. It has no separate chronological train/Validation/Holdout gate.
The static panel includes assets such as BUSD and contracts no longer suitable
for a point-in-time current execution universe. The repository itself warns
that the presented portfolios are not intended as cryptocurrency investment
strategies and that execution costs degrade them.

Repository: `https://github.com/ARahimiQuant/lead-lag-portfolios`

## Architecture and economics decision

No lead-lag expert, new data ingestion, basket executor or V4 adapter is built.
The available sources fail at least these prebuild requirements:

1. net economics under CostModelV1;
2. point-in-time executable universe and delisting lineage;
3. a frozen OOS selection contract;
4. single-intent compatibility or a separately approved portfolio-parent
   lifecycle;
5. funding and simultaneous multi-position execution accounting.

Adapting the idea to 1h, selecting only one follower, changing the hedge, or
optimizing the lookback would create a new internally invented strategy. Those
choices cannot be inferred from the cited result.

## Reopen condition

Reconsider only if an external source or operator-approved new hypothesis
freezes an exact point-in-time 1h/4h rule, a compatible portfolio ownership
model and conservative net-cost economics before outcomes are inspected.

## Rollback

Remove this decision and its mechanism-registry entry. No runtime rollback is
needed because Collector, Feature Engine, MarketContext, V4, services,
configuration and exchange state are untouched.
