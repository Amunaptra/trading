# Alpha Program Research Audit V2

Date: 2026-08-17  
Status: **PHASE 1 COMPLETE — RESEARCH-ONLY / NO RUNTIME AUTHORITY**

## Status counts

| Status | Count |
|---|---:|
| PROMOTION_ELIGIBLE | 0 |
| FALSIFIED_LOCAL | 5 |
| NON_EVIDENCE_LOCAL | 1 |
| NO_OPPORTUNITY | 1 |
| CAPACITY_FAIL | 1 |
| DATA_UNIDENTIFIED | 1 |
| PLATFORM_BLOCKED | 1 |
| EXECUTION_BLOCKED | 0 |
| PROVENANCE_HOLD | 0 |

The registry contains ten records because the prior combined
`funding/OI crowding fade` record is split into two independently bounded
observables. This does not create a new strategy or trial.

## Findings

1. The current promotion candidate count of zero is correct.
2. `CLOSED` was too broad. Capacity failure, opportunity absence, platform
   limitations and unidentified data/execution contracts are not economic
   mechanism falsifications.
3. The OI fade result is valid only for its documented 3.3-month window. It is
   now classified `FALSIFIED_LOCAL` with `LIMITED_OI_WINDOW`, not as an
   18-month or universal falsification.
4. The live OI seal and dataset path exist. Per-file acquisition checksums and
   request ledger are incomplete, so acquisition provenance is `PARTIAL`, but
   the result is not placed on `PROVENANCE_HOLD`.
5. The 18-month raw 1h kline archives retain trade count and taker-buy volume
   fields. This supports a coarse research-only order-flow proxy without
   changing the closed-candle production Feature Engine.
6. CostModelV1 stays frozen for sealed V1 outcomes. CostModelV2 separates fee,
   spread, slippage/impact, maker adverse selection and signed funding for new
   pre-registered research only.

## Architecture proof

- Collector: unchanged.
- Production Feature Engine: unchanged.
- MarketContext/regime: unchanged.
- Allocator contracts: unchanged.
- V4/runtime/config/services/exchange: unchanged.
- New code imports no exchange client and has no service, timer, intent,
  quantity, leverage or order-mechanics path.
- Validation and Holdout outcomes were not accessed.

## Next authorized research sequence

1. Complete the componentized cost evidence adapter using declared account fee
   and forward-observed BBO/slippage data; historical unavailable components
   remain `ESTIMATED`.
2. Pre-register and hash the three independent candidate contracts before any
   outcome run: factor-neutral residual convergence, coarse/order-level
   aggressor flow, and premium/basis convergence.
3. Run the no-new-data factor-neutral Development kill-test first.
4. Audit 15m kline availability; use official aggTrades backfill only when the
   coarse 1h/15m schema cannot identify the order-flow mechanism.
5. Never open Validation or Holdout unless the frozen Development gate passes.

## Rollback

Remove only V2 audit/specification files, `cost_model_v2.py` and their tests.
Restore no runtime file and restart no service because the hot path is outside
this change.
