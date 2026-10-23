# Codex Review: ADR-CPC-EXPLOSION-V2-EXPERIMENT-MATRIX-007

Status: REQUIRED CORRECTIONS BEFORE IMPLEMENTATION

1. `FRESH` and `EXTENDED` are mandatory role slices inside every true parameter candidate, not separate candidates. `MATURE` is a negative control only.
2. The frozen first matrix has three true candidates:
   - `v2_c0_baseline`: minimum risk 40 bps, cost stress 10 bps, existing activation cutoff and config hash.
   - `v2_c1_risk_floor_50`: minimum risk 50 bps, cost stress 10 bps, a new immutable activation cutoff at deployment.
   - `v2_c2_cost_stress_15`: minimum risk 40 bps, cost stress 15 bps, a new immutable activation cutoff at deployment.
   Historical rows for C1/C2 are diagnostic only and cannot satisfy forward gates.
3. Winner selection is per `role x direction`. Pooled/all results are diagnostic only. Opposite Long/Short signs are reported; they do not disqualify a direction-specific winner.
4. Selection uses cost-ready decided independent decision boundaries only. Required: at least 150 such boundaries, at least 30x24 hours forward span, exactly six chronological boundary blocks, at most one negative block.
5. Use deterministic decision-boundary-cluster bootstrap with 2,000 resamples. Seed derives from candidate/config/slice so repeated runs are stable.
6. The selection gate is a 95% clustered-bootstrap CI strictly above zero for cost-stressed E[R]. Wilson 95% remains descriptive for target-hit rate.
7. Freeze the matrix after activation. Adding a candidate requires a new version/config entry. Never retune a candidate in place or delete a loser.
8. V1 and the current single-cohort V2 evaluator remain immutable. Read ledgers once, add no network/Binance requests, retain authority `NONE`.
9. Writes must be atomic and runtime bounded. Separate candidate files plus a bounded aggregate UI index are approved.
10. UI may receive an additive experiment table after tests. No automatic promotion or execution/config mutation is allowed.

