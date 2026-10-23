# ADR-039: Bounded Marketable IOC for Demo Fill Validation

**Status:** ACCEPTED - operator approved
**Date:** 2026-08-12
**Decider:** Operator
**Scope:** Pilot Runtime v0 V4 entry policy

## Context

Seven natural Binance Demo submissions were acknowledged but none filled.
Every LONG IOC limit was below the complete one-minute market range at submit.
The old policy placed an immediate-or-cancel order at the stale pullback-zone
edge after a reclaim trigger. Trigger-to-submit delay was 48-240 seconds.
The final guard also treated a below-market LONG limit distance as zero cost,
so it did not reject a non-marketable IOC.

## Decision

- Keep order mechanics owned by V4 and keep `LIMIT + IOC`.
- Keep the alpha-provided entry zone and maximum execution cost bound.
- Deterministically set the V4 IOC cap/floor to the zone edge plus/minus the
  explicit maximum execution-cost bps.
- At final guard, require BUY limit >= current ask and SELL limit <= current
  bid. Otherwise return `non_marketable_ioc` without an exchange write.
- Measure adverse quote cost from the executable ask/bid relative to the
  strategy entry-zone edge. The bounded IOC cap/floor is a worst acceptable
  exchange price, not an expected fill, and must not be measured as execution
  cost from mid. A quote still inside the strategy zone therefore contributes
  no adverse zone drift; spread remains an independent cost floor.
- Fetch independent account, position, order, bracket, exchange-info and book
  reads concurrently in the final-guard hot path and persist per-read latency.
- Do not convert the entry to an unbounded market order.
- Treat same symbol/side/trigger-event-time as one natural trigger cohort;
  a second setup identity is invalidated before a second intent is created.

## Verification

- Historical counterfactual: six of seven prior IOC attempts become
  marketable within the existing 8 bps bound; the 90 bps stale ETH attempt is
  correctly blocked.
- Unit/regression tests cover deterministic cap price, bid/ask marketability,
  policy version pinning, directional quote-cost semantics and duplicate
  trigger cohort rejection.
- Final acceptance remains a new natural Demo fill followed by exchange
  protection, lifecycle and V4 trailing evidence.

## Rollback

Restore the timestamped `backup/ioc_fill_*` source set, run the Pilot test
suite and restart `pilot-runtime-v0-readiness.service`. Reconcile Demo account
orders/positions before restoring NORMAL.
