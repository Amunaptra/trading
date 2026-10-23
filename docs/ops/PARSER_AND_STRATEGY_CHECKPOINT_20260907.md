# Parser and strategy checkpoint

Date: 2026-09-07. Read-only investigation; no runtime rule changed.

## Parser evidence

- Earliest durable connection coverage: 2026-09-02 23:26:09.176 UTC.
- Around the documented parser deployment, coverage changes from sequence 2
  to 1 with previous interval end 1788614802504 and next start 1788614811439
  (2026-09-05 13:26:51.439 UTC). Boundary record SHA256:
  938c02e6e5fb60344db45ac02d67b4d525db88885b7bcb915d345c21f5e4a08a4.
- First durable event received at 2026-09-05 13:33:06.325 UTC, with matching
  Docker log at 13:33:06.337193112 UTC. Event hash:
  edd432677b300918b578f625b2890a6c8ea24ab0949cf6a6656c3822a72ef599.
- First event raw payload contains st/ps inside order `o`, not at envelope
  top level. This is consistent with the compatibility-fix history.
- These observations locate the suspect prefix and a restart boundary, but
  coverage records carry no parser version/code hash. A first event or
  sequence reset alone must not be promoted to a certified parser epoch.
- Old connection coverage is not certified zero-event evidence. Raw rows
  have NOT been rewritten, removed or retrospectively certified.
- Remaining implementation: a source-quality epoch contract and explicit
  uncertified-prefix handling across readers; test before deployment.

## Strategy work does not depend on new liquidation warmup

CPC's sealed input contract uses closed 1h bars, taker volume, OI and funding;
it does not use the new forceOrder collection. Its accounting review need
not wait for 30 days of that collection. Its historical OI path is not the
Phase 4 OI destruction module fixed in the preceding turn.

The actual generic runner imports trend_continuation_pullback_v1.cost_model.
That module uses NORMALIZED_PLANNED_NOTIONAL_USDT=1.0 and quantity=1/entry.
Fee is 0.0005 per side, adverse spread/slippage drag is 0.0003+0.0005 per
side, and funding cash flow is signed against the position. These are
frozen modeled assumptions, not demonstrated real execution costs.

Existing August changelog says an independent arithmetic check already
matched 29 fields and the signed report. Do not run the strategy replay
again merely to reproduce that summary. First locate and read its saved
independent_recalc.json and costed_results.jsonl, matching recorded hashes.
Those artifacts were not found in the expected research_lab CPC directory
on TrueNAS or the old AI host during this check. This is a location gap,
not evidence they were deleted. An overly broad data-lake search was stopped
to avoid unnecessary filesystem load. Backup/archive pointers are next.

Existing documented result remains 336 episodes, positive normalized point
estimate, PF 1.0691 and CI95 including zero. Original promotion prohibition
is unchanged. CPC is an accounting-review candidate, not an approved engine.

## Completion checkpoints

1. Parser prefix handled explicitly; capture continues, no invented zeros.
2. Existing strategy evidence located and economics explained in comparable
   units, including why each candidate failed and what is missing.
3. Only after a specific operator-approved candidate and risk/execution card:
   controlled demo integration. No guaranteed profit or arbitrary go-live date.

No new strategy search, threshold change, sealed outcome rerun or live trade
was performed in this investigation. Nomic indexing remains pending.
