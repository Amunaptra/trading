# ADR-CPC-PROFIT-LOCK-BOUNDARY-008 — Global USDT profit-lock applies to frozen single-target engines

Status: ACCEPTED (operator-approved 2026-10-01)

## Context

CPC's frozen risk contract (`research_lab/alpha_program_v1/cpc_protection_plan.py`)
specifies exactly one 2R take-profit target and carries no profit-lock tier of
its own. `execution_layer_v4/profit_lock_mirror_once.py` nonetheless applies a
shared, global USDT-denominated profit-lock ladder (`execution_layer_v4/config/settings.json`,
e.g. the 1h tier: `+1.5 USDT trigger -> +1.0 USDT lock`) to every open
position regardless of originating engine — the file performs zero
per-engine filtering anywhere (confirmed by exhaustive case-insensitive
grep for "cpc" in it: 0 matches).

On 2026-09-24 a live incident (PLAY) showed this guard's `v4pl_` stop being
misread by the CPC portfolio guard as a foreign/unmanaged order, which then
blocked new entries. The fix made the guard *tolerate* the `v4pl_` stop as a
recognized, managed auxiliary protection, rather than removing profit-lock
from CPC positions. That was a compatibility patch; it was never a decision
about whether this interaction should exist at all. This ADR makes that
decision explicit.

## Decision

The interaction is accepted, not removed. A classic USDT profit-lock
tightening a CPC-origin (or any future frozen-single-target engine's) stop
in the position's favor is compatible with that engine's frozen contract,
because by construction it can only ever move the stop *toward* locking in
*more* profit than the frozen target alone guarantees on a stop-out before
target. It does not create a second target, and it does not alter the
entry, direction, or sizing logic that the frozen contract actually claims
to freeze. This is now an explicit, documented acceptance, not an
undocumented side effect of shared infrastructure.

## What does not change

- `cpc_protection_plan.py` keeps producing exactly one target; this ADR does
  not add a second target or any profit-lock concept to CPC's own frozen
  contract.
- `profit_lock_mirror_once.py` keeps applying the shared ladder without
  per-engine filtering. No code change is required or made by this ADR.
- This does not touch the separate, already-fixed `tp2` fail-open defect
  (`profit_lock_mirror_once.py:1458`), which is an unrelated defensive bug
  fix, not a policy decision.

## Falsification

This acceptance is wrong, and must be revisited with a new ADR (not a
silent patch), if either of the following is shown:

- a scenario where the profit-lock-tightened stop can trigger *before* the
  frozen contract's own invalidation/stop level, in a way that locks in a
  worse outcome than no profit-lock would have produced; or
- once enough closed-trade evidence exists for a frozen-single-target
  engine, the realized R distribution is measurably degraded by the
  profit-lock interaction relative to a matched cohort without it.

## Operator seal

Signature: "tamam dır devam edebilirsin okudum" (2026-10-01), given in
direct response to a condensed written summary of this decision's exact
reasoning and falsification condition, presented in chat for review before
this file was written.

Recorded by: Claude (Sonnet 5), independent audit session, 2026-10-01.
