# Perpetual-Spot Basis Forward Prebuild Gate Result V1

Date: 2026-09-02  
Candidate: `HYP-PERP-BASIS-CONVERGENCE-0005-V0`  
Decision: `REJECT_PREBUILD_ECONOMICS_NO_ENTRY_ELIGIBLE`  
Authority: research-only; runtime and strategy authority `NONE`

## Result

The forward BBO/depth capture is structurally valid and now contains 4,267
five-minute parent records. The sealed chain verified successfully. Across
39,685 eligible symbol observations, the maximum immediately executable
positive premium (`perpetual bid / spot ask - 1`) was 34.9411 bps; p99 was
7.3394 bps.

The frozen candidate requires entry premium strictly above two times expected
full two-leg round-trip friction. Applying only the existing 5 bps-per-side fee
floor over four execution sides gives the most permissive deterministic
hurdle: `2 * (4 * 5 bps) = 40 bps`. Spread, slippage and depth impact were
deliberately omitted; including them can only raise the hurdle. Zero
observations exceeded 40 bps.

No entry cohort exists, so no future return, convergence outcome, funding PnL,
Validation or Holdout result was opened. This is a prebuild economics rejection,
not a losing backtest.

## Evidence

- Machine report:
  `research_lab/reports/basis_forward_prebuild_gate_v1_20260902.json`
- Evaluator:
  `research_lab/alpha_program_v1/evaluate_basis_forward_prebuild_gate_v1.py`
- Report payload SHA-256:
  `0b7a0e5e9f747e885ff941cc97d986aa5200c9713f40f669a21f57ade81d9bbd`
- Report file SHA-256:
  `68ec2c90fdc8a4c952818a84b0768efd6e82496f5b69e09a189581d294ab54cf`
- Unit tests: 3/3 PASS.

## Boundaries

Collector, V4, exchange, capital and capture files were not changed. The
capture may remain active as auxiliary market evidence, but it has no authority
to reopen this frozen candidate. Reopening requires a naturally observed
premium above the unchanged hurdle; outcome-driven multiplier or cost
relaxation is forbidden.
