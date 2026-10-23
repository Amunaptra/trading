# Terminal zero-fill evidence exists outside the prospective input projection

## Finding and scope

GTCUSDT long candidate
`1d11002e1296ffbc7abd52c78ea3bf420625c60b444b634793aeb012ad213af2`
at18:30UTC has ledger/attempt TERMINAL_ZERO_FILL/released=true, no saved entry
order, intent or canonical close. The current sealed reader calls it
ENTRY_NOT_PROVEN because it receives no terminal exchange response.
That conservative classification is NOT an incorrect cash calculation.

The complete terminal RESULT response is already in the existing safe write
journal: order267280694, EXPIRED, executedQty0, cumQty0, origQty374.4,
BUY LIMIT IOC/BOTH GTCUSDT, exact candidate-derived clientID. Thus this is
independently evidenced as a known unfilled attempt by a cold sidecar. It is
not a stopped trade, not a winner, not a new zero-return trade.

Root of this specific evidence projection gap: reservations'
reconcile_terminal_zero_fill validates the exact authenticated terminal lookup
then updates only state. The attempted entry RESULT is durably logged by the
existing BinanceClient safe write logger, but neither reservation payload nor
prospective accounting input joins that journal receipt. The reader must not
trust a terminal state label alone or invent a fill. This is NOT the economic
root cause of the stop series, and it does not justify a trading gate.

## Authoritative retained proof

Bounded read of only the latest262144 journal bytes, with incomplete firstline
discarded:261637bytes read, one exact client match. No full log/archive scan.
Path execution_layer_v4/runtime/exchange_write_events.jsonl, offset4933273,
length970bytes, line SHA256
`429284e11ff55921201ca22f6a0f0463fba6f617e70bcf2cc600a973508de2a2`.
Compact JSON plus newline reconstructed from the saved event reproduces this
exact SHA/length; no request signature/key/secret included.

Claim1792348205707 <= exchange update1792348205941 <= RESULT logged1792348206098
<= attemptfinish1792348206561. Actual response HTTP200/ok; original requested
symbol/side/client/quantity/limit/IOC match. EXPIRED with executedQty0 is terminal;
positive partial EXPIRED fills are explicitly rejected by this proof.

Capture at18:32:05.302358UTC:
data_lake/research/successor_wallet_reset_20261018_v1/goal_followup_20261018T1832_v1.json,
SHA `03b8095f09fe781a672db24bc4e0b5f35b9114418fa99b4eee4a54d9a7d7ba6c`.
Same actualconsumerPID1264621 live; source/financial pins and canonical parity
verified.49owners=41CLOSED/2FILLED/4EXPIRED_UNSENT/1TERMINAL_ZERO_FILL/
1ACCOUNT_RESET_UNRESOLVED. No new close vs18:21, STRK/S remain open.
No new signed/unsigned market/exchange request was made by this audit.

## Cold implementation and tests

tools/prove_successor_zero_fill_evidence_20261018.py checks source-plan digest,
candidate/binding/attempt/plan identity, matching full terminal RESULT, quantity,
request price, order type, side, original clocks, and absence of contradictory
entry/intent/close. Missing witness, wrong client, NEW ACK, positive partial or
negative quantity, unknown state and contradictory fill fail proof.

Frozen packet data_lake/research/successor_zero_fill_evidence_20261018_v1/
contains journal_match_v1.json and proof_v1.json, classification
KNOWN_TERMINAL_ZERO_FILL_SIDECAR. Original reader output/classification retained
alongside it. Attempt remains in its denominator; tradecash/outcome remain null.
This does NOT assert whole-account flatness; two other trades remain open.

`python -m unittest tools.test_successor_zero_fill_evidence_20261018 tools.test_successor_prospective_accounting_20261018 -q`

22 local tests PASS (9new proof controls +13existing prospective tests).
These establish evidence handling, not profitable strategy performance.

## Proposed permanent reporting remedy, NOT deployed

For a separately versioned cold-reader extension, accept an explicitly pinned
receipt sidecar keyed by candidate/plan/original entry client/order identity.
Promote only fully witnessed terminal-zero attempts into a distinct known-unfilled
category. Missing/invalid/contradictory witness stays unknown. Preserve source,
intent, attempt, actual-entry and cash denominators; never change financial PnL,
trade eligibility, seal/window or ownership. Do not reinterpret a positive partial
fill as unfilled or release any live reservation from this research path.

No production code/config/ledger/UI/order/restart change, original sealed reader
unchanged, no new daemon/timer or gate. Local additive sidecar only; no
operational rollback required. ZK resetunknown and both actual opens remain
unresolved; this proof cannot finalize the economic cohort or the active goal.
