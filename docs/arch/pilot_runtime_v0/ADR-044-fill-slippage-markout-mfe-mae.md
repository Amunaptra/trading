# ADR-044 — Fill slippage, markout, MFE and MAE metrics

Date: 2026-08-13
Status: ACCEPTED, waiting for new natural Demo fill

## Decision

After the natural-fill acceptance package is refreshed, the Pilot cycle builds
one bounded metric snapshot per filled execution and then rebuilds analytics.
The snapshot measures side-aware entry slippage, current markout, and preserves
running MFE/MAE in R units. Signed distributions are used so favorable
slippage and adverse MAE are not incorrectly clamped to zero.

Capture ratio and giveback remain unavailable until a terminal exchange close
and exit price are present. No synthetic terminal value is allowed.

## Boundaries and verification

- Inputs are new Pilot runtime evidence and V4 lifecycle handoff only.
- No exchange or collector write; no strategy/risk/execution-policy change.
- Cycle order is acceptance -> fill metrics -> analytics.
- Pilot suite: 126/126 PASS locally and live.
- Live timer cycle completed SUCCESS and refreshed the empty metric index as
  `WAITING_FOR_NEW_NATURAL_FILL`.

## Rollback

Use the changelog backup to restore analytics and cycle orchestration, then
remove the added metric modules and test.
