# Original394 structural sources: immutable plan and reservation lineage

Frozen inventory de2fa0984869c7dbdcf1b13c24e400248100af6f5cf62c7363bf81cb239c406c;
actual170 role parent1e72df4afeb8daf7da6dfc89b3e11bc32aabd5a586c1297a594022f2e4112741.
Retain all394 original ENTRY_WINDOW_OBSERVED sources. Query existing reservation
SQLite schema2 using mode=ro/query_only, one short read transaction, exact IDs.
No ledger constructor, schema init, exchange access, config or runtime writes.
Persist the scoped query snapshot in cold staging once, then analyze that snapshot
on both hosts. Snapshot is CURRENT lifecycle, NOT state as of old archive head.

Owner linkage requires sealed original signal plan/candidate/side/close/versions,
original fixed stop/target/frozen-breakout level. Original signal entry reference
may differ from joined public VWAP:do not falsely report this as source drift.
Validate binding seal/plan identity. For recorded fills verify intent plan/source
identity, original levels and matching entry order/client IDs. Match the original
join_evidence_id against archived market result; no symbol-close-only promotion.
This validates stored identity, NOT independent Binance response authentication.

Missing reservation remains NO_DURABLE_RESERVATION_OBSERVED. Absence does not prove
no draft/publication/consumer read, a specific rejection or an execution bug.
Do not invent historic pre-reservation reasons from today's eight recent attempts.
Keep current closed/open/zero-fill/unknown states and original170 cohort membership
separate. Optional bounded canonical read-model snapshot supplies known evaluation
eligibility/exclusion/net facts, not fabricated PnL for unfilled candidates.
No source selection rule, cost threshold, risk budget or short-disable patch.
