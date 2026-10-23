# CPC funding quality sensitivity result V1

Date: 2026-09-21

Status: `RETROSPECTIVE_SENSITIVITY_ONLY`

Authority: `RESEARCH_ONLY`; runtime, Demo execution and capital authority are
all `NONE`.

## Question

Does treating a sufficiently populated, constant funding window as
`NO_VARIATION` with a neutral decision signal improve CPC V1 selection and
economics, while raw `funding_z30` remains null and genuinely missing or invalid
evidence remains fail-closed?

## Method and boundary

- Baseline and treatment consumed one shared materialized panel.
- Baseline used the exact frozen CPC V1 selector.
- Treatment replaced the decision input with `0.0` only on rows classified
  `NO_VARIATION`; raw `funding_z30` stayed null.
- Absolute funding was telemetry-only and could not change eligibility.
- Missing, insufficient, non-finite and invalid inputs remained fail-closed.
- The current dataset snapshot was sealed before any outcome replay with
  manifest `99eaf4115721c88775befdaeae0a2a2452d8fb77304015378faa7f150609ea79`.
- Its outcome-free baseline capacity was sealed at 705 total candidates and
  367 validation candidates. This is not the older `608e15...` snapshot and
  does not amend the older sealed V1 verdict.
- Historical Parquet does not retain receipt timestamps. The result is an
  event-time retrospective sensitivity test, not a strict knowledge-time
  causal replay.

## Result

| Metric | V1 baseline | NO_VARIATION pass |
|---|---:|---:|
| Selected total / validation | 705 / 367 | 773 / 402 |
| Costed validation trades | 332 | 361 |
| Net expectancy per normalized 1 USDT | 0.0001000 | 0.0004122 |
| Net sum normalized USDT | 0.033204 | 0.148800 |
| Profit factor | 1.0046 | 1.0194 |
| Win rate | 36.45% | 36.01% |
| Cost stress 1.5x expectancy | -0.001202 | -0.000889 |
| Net expectancy CI95 | [-0.005565, 0.005801] | [-0.004515, 0.005573] |
| Evaluator verdict | FALSIFIED_VALIDATION | FALSIFIED_VALIDATION |

Post-cooldown lineage was 667 unchanged, 76 added, 30 displaced and 8 removed.
The paired UTC-day total normalized net delta was `+0.115596` in aggregate and
`+0.003124` per day. Its deterministic 10,000-resample CI95 was
`[-0.026133, +0.034961]`, which includes zero.

## Decision

The technical criticism was valid: `NO_VARIATION` is not the same state as
missing or corrupt funding evidence, and separating it materially restores
candidate capacity. The retrospective economic evidence, however, is not
strong enough to authorize a live rule change. Both arms fail the economic
gate, the paired improvement interval includes zero, and 1.5x cost stress is
negative.

Therefore:

1. Keep the classifier and experiment harness as research artifacts.
2. Do not bind `NO_VARIATION -> decision signal 0` into live CPC yet.
3. Add quality-state telemetry to forward observation without changing
   eligibility, then preregister a fresh forward OOS comparison.
4. Keep any absolute-funding veto as a separate future experiment.

## Evidence

- `research_lab/validation_harness/cpc_funding_quality_sensitivity_v1/outputs/run_20260920_02/paired_report.json`
- `research_lab/validation_harness/cpc_funding_quality_sensitivity_v1/outputs/run_20260920_02/result_integrity.json`
- Report payload SHA-256:
  `7e91e62b31a7a7043d922cfd1171d0a5513a64907587b359aa79c1b1572dd041`
- Unit tests: 16/16 passed locally and in the TrueNAS manager container.

