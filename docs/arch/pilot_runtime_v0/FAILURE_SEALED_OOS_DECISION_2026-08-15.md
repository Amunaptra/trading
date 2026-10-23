# Failure V0 sealed OOS decision — 2026-08-15

## Decision

The two frozen V16 local-risk C hypotheses are **unconditional OOS FAIL**. No
tested parameter set is selected, promoted or enabled. The sealed OOS window
must not be reused for parameter adjustment.

Scope correction (2026-08-15): V16 did not bind the existing causal
`MarketContextV1` result or ADR-052's mandatory `not SHOCK` condition to its
outcome cells. It is therefore an immutable regimeless baseline failure, not a
valid final rejection of the architecture-complete, regime-conditioned Failure
hypothesis. This correction does not change, delete or reuse the sealed result.

## Precommit

- precommit digest:
  `7792f6e8fa1811025223ec0e034b2285a9f7d0b00c683667ebcb8d24e269298f`;
- precommit file SHA-256:
  `c6b1ea7f2d36b80e1c44a0676a47210b99e07e36a4954df94e9f296666d1f516`;
- development window: 2026-02-12 through 2026-05-18;
- OOS load/warm-up: 2026-05-19 through 2026-05-31;
- sealed score window: 2026-06-01 through 2026-06-19;
- trial budget: two separately frozen latch hypotheses;
- shared geometry/target: C local risk, minimum 1.00R room, gross room above
  8 bps sensitivity, target 1.00R, 8-hour outcome.

## Result

| Frozen hypothesis | Target first | Stop first | Ambiguous | Gross R | Gross R/event |
|---|---:|---:|---:|---:|---:|
| retained <=0.25 | 15 | 28 | 0 | -13R | -0.3023R |
| adverse >=50 bps | 12 | 24 | 0 | -12R | -0.3333R |

Gross R counts target as +1R, stop as -1R and ambiguity as a non-win. Both
hypotheses fail before fee, spread, slippage and funding, so all-cost evidence
can only worsen this result.

## Integrity

- archive acquisition dry-run: 480/480 available;
- archive acquisition execute: 480/480 downloaded and ZIP-validated;
- complete OOS load coverage: 960/960 symbol/timeframe/day archives;
- OOS report digest:
  `ab7cec103abc4c8ffe624c6bb28c7ba29542a50e8549d202f7fd7bf188482e03`;
- OOS artifact SHA-256:
  `b5d8fb1d29c390606a18dd9b13b4e9a42854e282aea79a36d951cc84e59547d9`.

## Consequence

Failure V0 remains research-only and candidate execution stays false. ADR-054
remains the canonical geometry contract, but neither canonical nor tested
alternative geometry has promotion evidence. Regime-conditioned development
must use causal closed-1h context, preserve sides and cohorts separately, and
exclude SHOCK before any new precommit. Any surviving new hypothesis requires a
new untouched OOS period; V16 cannot be recycled.
