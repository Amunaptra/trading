# ADR-043 — Automatic natural-fill acceptance package

Date: 2026-08-12
Status: ACCEPTED, waiting for new natural Demo fill

## Decision

Every Pilot cycle builds a bounded, read-only acceptance index after analytics.
When a new `ENTRY_FILLED` journal event exists, one atomic evidence package per
execution is created under `pilot_runtime_v0/runtime/fill_acceptance/`.

The package binds the Pilot execution journal to V4 lifecycle handoff,
lifecycle reconciliation, profit-lock read model, closed-trade record, and the
latest exchange startup audit through source hashes. It records fill,
protection, protected-open and terminal-close acceptance flags independently.

## Boundaries

- No exchange write and no collector write.
- No historical fill reconstruction.
- No strategy, context, risk, leverage, sizing or execution-policy change.
- V4 remains the protection, lifecycle and trailing owner.
- Runtime output is a bounded snapshot/read model, not a decision input.

## Verification

- Pilot unit suite: 125/125 PASS locally and live.
- Empty state is explicitly `WAITING_FOR_NEW_NATURAL_FILL`.
- Generated snapshot declares both exchange and collector writes false.
- Final acceptance remains pending until a new natural Demo fill creates a
  complete evidence package.

## Rollback

Restore `pilot_runtime_v0/run_cycle_once.py` from the changelog backup and
remove the two new modules and focused test. No exchange rollback is required.
