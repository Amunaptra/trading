# ADR-042 — Fill lifecycle observability and Nomic path filter

Date: 2026-08-12

## Decision

- A positive exchange fill is durably recorded once as `ENTRY_FILLED` before post-fill protection begins.
- V4 records `PROTECTED_OPEN` after protection verification and lifecycle handoff.
- V4 records emergency-close start, exchange acknowledgement/failure, and flat verification as separate durable events.
- Analytics measures `ack_to_fill` only from `SUBMIT_ACKNOWLEDGED -> ENTRY_FILLED`; it remains explicitly unavailable until a new natural fill produces that event.
- Project-memory exclusions match directory segments/prefixes, not arbitrary substrings. `pilot_runtime_v0` architecture documents are therefore indexable while actual `runtime/` history remains excluded.

## Architecture compliance

- V4 remains the execution/protection owner.
- The journal remains append-only and idempotent per execution/event type.
- No historical event is fabricated for the earlier ETH fill.
- Collector, Chronos, sentiment, strategy decisions, leverage, sizing, and exchange configuration are unchanged.

## Verification and rollback

- Local Pilot suite: 123/123 PASS.
- Local/live targeted lifecycle and analytics tests: 5/5 PASS.
- Live demo readiness: ready; 0 open positions and 0 open orders at verification time.
- Nomic index: 138 sources, 1614 chunks; ADR-040 and ADR-041 each present in SQLite.
- Rollback uses the timestamped live backups recorded in the changelog.
