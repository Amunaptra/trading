# Research Decision Taxonomy V2

Date: 2026-09-02

## Purpose

Research decisions must distinguish a frozen specification result from the
underlying market mechanism. A failed threshold, capacity estimate, or one
parameterization does not prove that the mechanism is impossible.

## Required result levels

1. **Observation** — the measured sample, costs, regimes, time folds and
   concentration.
2. **Specification result** — what happened to the exact frozen rules that
   were measured.
3. **Evidence grade** — low, moderate or higher evidence according to sample
   and independent-period coverage. Low evidence means uncertainty, not zero
   opportunity.
4. **Mechanism state** — supported, contradicted, regime-dependent or not yet
   measured. This state cannot be inferred from a capacity gate alone.
5. **Authority** — research, Validation, demo or live authority. Positive
   Development results grant no execution authority.

## Correct semantics

- `CURRENT_SPEC_NO_ENTRY` means that the exact specification found no eligible
  entries. It is not equivalent to `MECHANISM_FALSIFIED`.
- `INSUFFICIENT_SAMPLE` lowers the evidence grade. It is not a performance
  failure unless the mechanism itself claims a minimum opportunity rate.
- A combined LONG/SHORT failure cannot erase a positive side decomposition.
  The positive side becomes a disclosed post-hoc descendant and requires a
  new identity plus untouched confirmation.
- Parameter surfaces are Development diagnostics. Every tested combination
  must be reported and their count disclosed.
- A strategy may advance to Validation only after one explicit champion is
  frozen. Validation remains one-shot and cannot be used for tuning.

## Runtime boundary

This taxonomy changes research interpretation only. It does not change V4,
Collector, exchange credentials, demo/live mode, capital, leverage or service
configuration.

