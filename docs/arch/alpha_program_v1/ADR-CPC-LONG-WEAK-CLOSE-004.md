# ADR-CPC-LONG-WEAK-CLOSE-004

## Decision

Long candidates remain eligible, but `EARLY_CONTINUATION` is demoted to the
existing closed-5m `RETEST_RESUME` route when both conditions hold at the
immutable 1h decision cutoff:

- directional decision-candle close location is below `0.60`; and
- either absolute 4h return is nonpositive or 1h momentum acceleration versus
  the prior three bars is nonpositive.

The rule does not reject the setup, alter ranking, risk, stop, target,
portfolio allocation, or protection. It only removes the no-confirmation
early-entry privilege from a weakly closed and non-confirming Long.

## Evidence and scope

The rule closes two distinct natural Demo failures:

- `VTHOUSDT`: Long selected with 4h return `-3.664%`, decision close location
  `0.421`, and positive 12h relative history. The old rank average allowed the
  stale 12h strength to mask current 4h decline.
- `BLESSUSDT`: Long selected with positive 4h/12h returns but momentum
  acceleration `-0.00749` and decision close location `0.540`; it stopped
  without positive excursion.

Natural winner preservation check at the same evidence cutoff keeps the early
route for `BTRUSDT`, `ACUUSDT`, `CAKEUSDT`, and `ETCUSDT`: each fails at least
one side of the conjunction. This is a bounded forward correction, not proof
of improved expectancy.

## Rollback and verification

Rollback removes `long_weak_close_guard` from the entry-quality policy and the
corresponding pure route branch. Verification requires focused unit replays,
the full Alpha CPC suite, the execution CPC suite, and a natural forward
candidate showing either the new retest reason or preserved early behavior.
