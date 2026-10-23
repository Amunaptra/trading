# CPC to V4 integration review — 2026-09-12

Status: local review, not a deployed adapter or risk approval.
Authority: ADR-CPC-DEMO-001 and ADR-CPC-DATA-002. Preserve frozen single 2R
target, 1.25 ATR initial stop and 24h horizon. Never disguise CPC as old pilot.

## Verified integration gaps

| Boundary | Current implementation | CPC requirement |
|---|---|---|
| Rebase | src/public_demo_rebase.py requires tp2_r > tp1_r | Separate single-target contract, no invented intermediate TP |
| Position quantity | protect_position_once.py split_tp_quantities defaults 50/50 | One target covers actual filled quantity, including partial entry fills |
| Order assembly | protect_position_once.py builds two TP requests | Explicit single-target branch; do not rely on zero-quantity skip as semantic support |
| Trigger rounding | round_trigger_prices floors every trigger | Preserve CPC directional geometry; verify no second rounding changes accepted risk/reward |
| Source identity | strategy_source_contracts.py recognizes other strategy versions | Add CPC version/producer/schema without aliasing old expert |
| Lifecycle | Existing V4 owns reconcile/stop protection | Verify single-target ACK, partial fill, exit, restart and duplicate handling before binding |

The pure cpc_demo_geometry component passes 14 local tests jointly with the
execution contract. This does not prove any of the downstream rows above.
No production V4 files have been changed for this review.

## Parallel work ownership

Claude CLI has been given OI scheduler analysis, a proposed patch and regression
tests, read-only tools only. Supervisor reviews returned patch before applying.
Live evidence during this turn: OI sweep 539269ms, 16 symbols beyond 660s,
status age 0.39s, cumulative errors70. Source freshness, not process liveness,
is the unresolved issue. Do not relax the freshness threshold to hide it.

Supervisor owns V4 integration mapping and final acceptance. Small local-model
tasks may be run sequentially on .61; no concurrent GPU model loading and no
delegated production/exchange authority. Other NAS projects remain out of scope.
