# Native stop creation-clock audit

## Finding

The prior hypothetical motif stops were frozen confirmed pivots. Native stops
are a different contract: the extreme of three bars ending at the signal close,
created only after the signal receipt. A historical touch of those bars cannot
be treated as a violation of a stop that did not yet exist.

All 115 retained native plans reproduce that three-bar stop, including all
60 stop closures, 38 profit locks and 17 target exits. No stop-window conflicts,
gaps or post-cutoff receipts. Comparison tolerance 1e-12 relative accommodates
float serialization only; it is not an entry parameter or tick-price override.

For the original 100, archived authenticated-owned entry clocks joined with
Demo MARK 1m paths cover the entire plan-created-to-fill interval. All covering
minutes, not merely completed minutes, remain on the safe side of the original
emitted stop. This includes all 52 original stop closures. Actual entry prices
are also on the safe side. Plan-to-fill spans 3357..13440 ms in this cohort.
The latter latency figures are from the report rows; no worker latency fix follows.

For later 15 there is no joined Demo MARK history in this audit; prefill status
is explicitly unavailable, NOT inferred safe. Their native stop reconstruction
does match. No new market request was made.

## What this rules out and what it does not

It rejects the hypothesis that these original losses came from an already touched
MARK stop between planning and fill. It does not prove contract-price tick history,
absence of every execution defect, or positive entry expectancy. Minute touches
would have remained timing-ambiguous unless inside a fully prefill minute; here
none of the covering minutes touch at all. Public/native and Demo are not silently
substituted for one another.

Do NOT deploy the prior hypothetical motif invalidation rule as a native repair.
Do NOT widen stops or alter protective-order reconciliation on this evidence.
No financial/config/Collector/runtime/service changes made.

## Verification and next source responsibility

6 dedicated tests PASS local and same Linux, covering long/short, partial minute
ambiguity, definite completed-minute touch, native mismatch, source conflict/gap,
future receipt and market identity. Full cohort report objects are compared before
publication, exact input/implementation hashes retained.

Root economic remedy remains OPEN. The existing three-bar stop is calculated
consistently, yet the direction/entry model still lacks demonstrated payoff.
Next work belongs to signal origin and causal impulse/continuation qualification,
not an executor or prefill-stop gate. Keep V4 ownership/protection intact.
