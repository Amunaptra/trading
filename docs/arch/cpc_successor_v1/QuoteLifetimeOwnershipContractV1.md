# One quote lifetime across preparation, reservation and submit

Status: execution-correctness contract; not a new strategy or economic seal.
The existing operator quote-age limit and signal expiry are not changed.

## Data ownership

Exchange book event/transaction time -> normalized quote observed_at_ms ->
immutable binding.quote_clock -> durable reservation -> first claim -> final
local admission -> exactly-one IOC transport -> fill/protection reconciliation.

HTTP read start, quote reception, binding preparation, durable claim and fill
are different clocks. Reconstructing a binding never renews price lifetime.
The binding hash includes the original quote proof. Its valid_until_ms equals
original observed_at_ms + the caller's existing max_quote_age_ms (at most2000).
It does not alter signal expires_at_ms, which remains the original close+15sec.
Price, quantity, SL, TP, candidate ID and signal plan hash are not repriced or
renewed by this contract. The API request does not contain internal clock data.

## State ownership and irreversible boundary

| Point | Evidence available | Allowed disposition |
| --- | --- | --- |
| RESERVED, before first claim | No entry attempt yet | Expired quote may become EXPIRED_UNSENT; keep tombstone |
| SUBMITTING, same live first caller, before POST | Private in-memory first-claim capability | Check time after final ledger-lock wait; expired -> durable known-unsent |
| Final local admission passes | Capability revoked before gateway invocation | Exactly one POST; transport/fill outcomes are reconciled |
| Crash, reopened ledger, or capability already revoked | Durable SUBMITTING/UNKNOWN alone cannot prove no POST | No inferred release and no resubmit |
| Existing positive fill, including old binding schema | Exact exchange/owner/protection evidence | Recover/manage protections without demanding a new entry quote |

The final time check occurs AFTER acquiring the last local ledger lock. A
clock check before waiting for that lock could become stale during contention.
Use the earlier of original signal expiry (exclusive) and quote expiry
(inclusive); exact age2000ms stays allowed under the existing2000ms policy.

The first-claim token exists only in the issuing ledger instance's memory. It
is not stored in SQLite, an intent, the binding, or a report. Reopening the same
database cannot reconstruct it. begin_post consumes it before calling the
gateway, and uncertainty/positive fills/terminal outcomes revoke it. Expired
known-unsent evidence stores original request/plan hashes and clocks, not the
token. No additional normal-path database commit or exchange request is added.

Known-unsent expiry does not stop a healthy sibling's batch or consume an open
position slot. Genuinely uncertain sends retain occupied capacity and existing
conservative recovery. A crash before the gateway is entered can still remain
ambiguous after restart: process liveness is not reconstructed from a timeout.

## Verification and explicit limits

Test both Long and Short, age at exact boundary, old-price/new-binding case,
expiry while committing a claim, expiry while waiting for the final local lock,
signal expiry, wrong request/claim identity, idempotent tombstones, fresh sibling
progress, actual network ambiguity, capability loss on reopen, capability
revocation at POST, and old positive-fill protection recovery. Real process-death
tests use disposable SQLite and a disk-FAKE exchange; they are not production
exchange crash-acceptance proof. Never force an unqualified trade to test clocks.

The clock guarantee concerns final local admission, not remote server arrival
or a guaranteed fill price. Scheduling/network/exchange/market risk still
exists; the original IOC price bound and reconciliation/protection ownership
remain responsible for those risks. Correct quote lifetime does not establish
directional predictive edge, prevent normal stop losses, or qualify a new source.

No source strategy, thresholds, max10 positions, max100USDT notional, adaptive
5–20x isolated leverage, or strategy-owned stop/target policy is changed.
Historical closed records are preserved. New bindings are identifiable by
quote_clock.schema_version=SuccessorDemoQuoteLifetimeV1 for execution-contract
comparison; this is not a clean history reset or a new financial strategy.
