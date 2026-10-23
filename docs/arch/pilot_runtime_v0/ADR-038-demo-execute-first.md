# ADR-038: Pilot Runtime v0 Demo-Execute-First Validation

**Status:** ACCEPTED - architecture freeze
**Date:** 2026-08-10
**Deciders:** Operator + ChatGPT Classic + Codex
**Scope:** Pilot Runtime v0 only

## Context

Architecture Decisions v1.2 freezes the pilot as `TREND_PULLBACK_V0`,
`BTCUSDT/ETHUSDT/SOLUSDT`, `1h/15m/5m`, LONG+SHORT mirror, with Collector and
the proven V4 execution behavior preserved. The document originally describes
the validation order as shadow-first and keeps live submit off.

The deployed Collector and V4 execution environment are both connected to
Binance Futures Demo. The operator has therefore decided that the exchange
behavior of the pilot must be validated by real Demo exchange side effects,
not inferred only from a local shadow simulator.

## Decision

Pilot Runtime v0 uses **DEMO-EXECUTE-FIRST** acceptance.

- `demo_execute` means authenticated orders sent only to
  `https://demo-fapi.binance.com` with Demo credentials.
- Real-money production endpoints and credentials are forbidden.
- Shadow/replay remains mandatory for deterministic contract, state-machine,
  fault-injection and regression tests, but is not the final proof of exchange
  ACK, fill, partial-fill, protection, cancellation or reconciliation behavior.
- No Demo submit is permitted until the durable write-ahead, deterministic
  client order ID, exchange lookup and startup reconciliation gates pass.
- The new alpha runtime does not call legacy `submit_entry_once.build_intent()`.
  It emits `TradeIntentV1` and hands it to a new thin adapter.
- The thin adapter may reuse proven V4 gateway, exchange-read, entry-policy,
  protection, lifecycle-reconciliation and profit-lock/trailing primitives.
  It must not import legacy alpha, Chronos, sentiment, scoring or sizing policy.

## Validation order

1. Contract and schema validation.
2. Deterministic replay and state-transition parity.
3. Local adapter dry-run with zero exchange side effects.
4. Crash/retry/duplicate/protection fault tests against fakes.
5. Pinned Binance Demo execution with minimal configured Demo risk.
6. Exchange ACK/fill/protection/reconcile evidence.
7. New-runtime-only execution analytics.

Steps 1-4 prove software invariants. Step 5-6 prove actual exchange behavior.

## Non-negotiable execution invariant

```text
VALIDATED TradeIntent
  -> durable INTENT_PREPARED write and fsync-equivalent boundary
  -> deterministic client_order_id
  -> exchange lookup(client_order_id)
     -> FOUND: reconcile; do not submit again
     -> NOT_FOUND: one controlled submit attempt
  -> durable ACK/REJECT/UNKNOWN event
  -> fill reconciliation
  -> exchange-resident protective stop
  -> protection verification
  -> PROTECTED_OPEN
```

An open exposure must never be classified as `PROTECTED_OPEN` until the
exchange-resident protective stop is verified. `NO_NEW_ENTRY`, `HALTED` and
`RECONCILING` must not disable protection maintenance for existing exposure.

## Consequences

- Demo exchange behavior becomes part of pilot acceptance.
- Existing V4 execution behavior is preserved at primitive level, not by
  preserving the legacy monolithic submit path.
- The current post-submit intent persistence in `submit_entry_once.py` is not
  sufficient for this adapter and is not reused as the journal boundary.
- Demo results prove integration behavior, not profitability or real-market
  fill fidelity.

## Rollback

Set the new runtime to `NO_NEW_ENTRY`, stop its single writer, reconcile all
known client IDs and Demo exchange state, verify protection for any remaining
Demo exposure, then disable the adapter. Collector and existing V4 services
remain independently operable.

## Supersedes

This ADR supersedes only the v1.2 Pilot Runtime phrases `shadow-first`, `V4
shadow execution` and `live submit default OFF` for the Binance Demo pilot.
It does not supersede ADR-001 through ADR-037 otherwise. Real-money live
submission remains forbidden and requires a separate future ADR and explicit
operator authorization.

