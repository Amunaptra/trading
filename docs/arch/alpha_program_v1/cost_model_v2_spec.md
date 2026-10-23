# Cost Model V2 Specification

Status: **RESEARCH-ONLY / NO RUNTIME AUTHORITY**  
Date: 2026-08-17  
Architecture authority: ADR-057 and `ResearchProtocolV1`

## Boundary

CostModelV1 remains frozen for every already-sealed V1 result. CostModelV2 is
the primary accounting contract only for newly pre-registered mechanisms. It
does not change Collector, Feature Engine, MarketContext, allocator or V4.

## Formula

```text
net_bps = gross_bps
        - commission
        - spread_crossing
        - impact_slippage
        - maker_adverse_selection
        + signed_funding_cashflow
```

Every entry, exit and instrument leg is accounted independently. Funding is
positive when received and negative when paid. It is zero only when a
point-in-time funding schedule proves that no funding event was carried.

## Evidence labels

- `ACTUAL`: directly observed account/exchange value with a source reference.
- `DECLARED`: frozen account tier or venue rule, not reconstructed from fills.
- `ESTIMATED`: bounded proxy because historical executable observations are
  unavailable.

The combined result inherits the weakest component label. An estimated
historical spread or slippage result must never be reported as `ACTUAL_COST`.

## Double-counting rule

If gross PnL is computed from executable bid/ask or actual fill prices, spread
crossing already embedded in that price cannot be subtracted again. Maker
execution additionally requires fill probability, queue position and adverse
selection evidence; a maker fee alone is not a maker fill model.

## BASE and STRESS

The scenarios are independently constructed, not `BASE * scalar`:

- BASE: actual/declared commission, median observed spread, median
  size-conditioned slippage and exact signed funding.
- STRESS: same commission, p95 observed spread, p95 size-conditioned slippage
  and adverse realized funding.

Until BBO/depth history exists, spread/slippage remain `ESTIMATED`. Legacy
26/39 bps results remain visible for comparison and are not rewritten.

## Failure and rollback

Missing provenance, negative friction, spread double-counting, or charging
maker adverse selection to a taker leg fails closed. Rollback removes only
`cost_model_v2.py`, its tests and this specification; no runtime restart or
exchange action is required.
