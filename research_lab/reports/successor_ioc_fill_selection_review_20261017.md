# IOC fill-selection hypothesis: no recorded zero-fill dropout in whole14 window

## Finding and next action

New read-only ledger capture at 2026-10-16T23:57:06.538882Z retains 779 owners:
751 CLOSED, 2 FILLED, 21 TERMINAL_ZERO_FILL, 3 TERMINAL_REJECTED and
2 EXPIRED_UNSENT. This is the whole CURRENT owner ledger, not the eligible561
closure cohort or a profitability denominator. CLOSED does not by itself mean
clean, fully audited, profitable or free from manual intervention.

The 21 zero-fill records have exact valid original signal-plan hashes,
candidate/symbol/plan/binding identity, Demo LIMIT/IOC request side/client ID,
positive price/quantity and causal source clock. Ten are long and eleven short.
No recorded zero-fill candidate lies within the original whole14 source-close
window [1792156199999,1792186499999]. Thus a distinction between successful IOC
fills and recorded terminal-zero-fill dropouts is NOT observed inside that
window. It is not a supported explanation for that cohort's six stops.

Do not switch entries to MARKET, expand the IOC allowance, extend expiry or add
an entry gate from this result. This does not establish that IOC selection is
harmless in all periods, that rejected/unreserved signals would have lost, or
that an unfilled order was a missed profitable trade. Their economic outcomes
remain UNKNOWN; no counterfactual fills/PnL were fabricated.

## Evidence limitation found in the existing ledger writer

All21 retain the terminal zero-fill STATE but no archived entry-order response.
`successor_reservations_v2.reconcile_terminal_zero_fill` validates the exact
terminal response, then updates only state; it does not persist that response.
This is a historical auditability limitation. It does NOT prove the responses
were not checked, a positive fill was forgotten, or that these21 were really
profitable missed entries. No signed exchange requery was performed.

For this reason the result is explicitly about recorded durable terminal states,
not an independent historical exchange-response audit. No ledger-genesis/full
chain proof or absence-of-deleted-history claim is made. Missing reservations
are not classified by this query. The IOC hypothesis remains unmeasured for
the21 historical price paths; it is not promoted into a causal explanation.

The missing response should be retained atomically with the terminal state in
a future audited ledger change if this question is pursued. No production
writer patch is included here: it would improve future evidence, not repair
the current source's stop expectancy, and is not presented as the goal's cure.

## Reproduction

Capture: tools/capture_successor_ioc_fill_inventory_20261017.py, staged only in
/tmp on .197, mode=ro, query_only, one bounded SQLite transaction, no ledger
constructor/schema migration. Existing state index is used for the21 payloads;
no full historical JSONL scan or new market request. Full local retained raw:
data_lake/research/successor_ioc_fill_inventory_20261017_v1/inventory.json,
SHA bc239c5a7437b3f291d055bb653fac9eb960fff32ed475ec05a990adc1908f4d.

The first stdout-only capture completed but its displayed output was truncated;
it is not the retained full input. The second capture above saved its full JSON
to a new /tmp output and was copied locally. No exchange order was resubmitted.

Analyzer: tools/analyze_successor_ioc_inventory_20261017.py. Original whole14
selection SHA bf1b1a7bd690fbf473caf3459ab820a26afe54d525cdfe67835a74cce47979c6.
CLI requires both exact input hashes and refuses existing output. An initial
analyzer run used an incorrect client-ID prefix length and failed closed before
writing output. Source binding code establishes30 hex characters, not28; the
corrected analyzer validates all21. This was an analyzer error, not a live bug.

Six pure local tests pass: inside/outside-window handling without PnL invention,
no input mutation, unknown missing evidence, hash/identity tampering, rehashed
foreign client ID, duplicate/incomplete inventory, clocks and read-only scope.

    python -m unittest tools.test_successor_ioc_inventory_20261017

Only cold research files and this local report/changelog changed. Capture file
creation in /tmp is not a runtime/financial deployment. No Collector, source,
activation, V4, service, risk, position, canonical history or order change.
Discarding cold files is the rollback. Economic root remedy remains OPEN.
