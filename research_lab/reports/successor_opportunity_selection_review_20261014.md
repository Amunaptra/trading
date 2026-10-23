# Selected-clock opportunity denominator and execution selection — 2026-10-14

## Evidence and scope

Expanded from43closed trades to ALL522symbols at their33source clocks:
17,226symbol/clock pairs,34,452side arms. Every required pattern pair found.
The clocks themselves were selected through executed closures, so this is NOT
an untouched outcome-independent birth cohort or all market opportunities.

Built a COLD SQLite research index from the already pinned22audit spans:
1,414,946,715bytes,17,226patterns and96,570Public closed receipts. Full committed
span hashes match prior capture; selected event hashes checked. DB integrity OK;
282,247,168bytes, SHA256 f95e265fdd7941cdfe3b9a8d42f2cf8994f0060ba329663f7308ab2eb86fbaf7.
This is NOT a new live DB, cache, service or signal dependency. Patterns retain
exact archive pointers instead of copying the large source archive into every
research row. Price and pattern queries now reuse this index, not raw rescans.
No exchange calls, Collector/runtime/config/order changes.

## Full source funnel

111native ENTRY_WINDOW_OBSERVED arms:56long/55short. Original pattern status
is not final book admission or executable permission. Selected clocks also have
24,038UNAVAILABLE,7,339WAIT_BREAKOUT,961INVALIDATED,848WAIT_CONTEXT,
766WAIT_RETEST and389WAIT_GEOMETRY arms. No new gate or feature fitting.

Read-only reservation/attempt journals captured as of this review, not backdated:
44owned canonical closures,25attempts without reservation,42without an attempt
ledger entry. The last group is NOT proved lost orders: its market/preparation
rejection or publication stage remains to join. Original market_admission often
says PENDING_CURRENT_COHORT and cannot prove final read/admission status.

## Public source-price first-contact diagnostics

Uses original native source-close entry, financial stop and target; existing
diagnostic code, NOT actual fills, profit-lock, fees, funding, capacity or portfolio.
Repeated signals and correlated coins are not independent trades. Same-bar both
levels would remain ambiguous; no such case appears here. Eight retained prefixes
are censored; their outcomes are not invented. No source gap/conflict excluded.

| Native source arms | Count | Original target first | Original stop first | Censored |
| --- | ---: | ---: | ---: | ---: |
| All | 111 | 33 | 70 | 8 |
| Long | 56 | 24 | 28 | 4 |
| Short | 55 | 9 | 42 | 4 |
| Executed/closed | 44 | 11 | 29 | 4 |
| Attempted, no reservation | 25 | 6 | 15 | 4 |
| No attempt ledger | 42 | 16 | 26 | 0 |

For long specifically, executed26have7target/17stop/2censored; no-attempt20have
12target/8stop. This is an association requiring pipeline-stage attribution,
NOT proof that existing safety/cost checks cause losses. Nonexecuted Public
targets may be economically unavailable on Demo because of spreads/basis/depth.
Short source weakness appears before V4 management and order submission in
these selected clocks; it is not solely a short profit-lock implementation story.

## Actual cash, kept separate from Public labels

All44owned closures pass full original bracket/closing-child/entry-cash joins:
25stops/14PL/5TP, net-12.88298012 before separately reconciled funding. Long26
net-1.87252907, short18net-11.01045105. This is NOT the prior43population:
the expanded clock cohort additionally includes LSK long, closed Oct13
15:51:49.047Z, net-1.52365750. It was outside the previous closure-delta sample,
not a new loss after the fee fix. Do not compare44to43as a forward result.

Attempt-without-reservation reasons:9Demo spread cap,7account/symbol/capacity,
3initial read invalid/unavailable,2fresh Demo quote unavailable,2Demo costs
outside original source policy,1Public-Demo basis bound,1final account read
invalid/unavailable. These are separate failure/economic categories; no guard
was weakened to retroactively admit a known winner.

## Verification and next action

Seven new tests PASS both hosts, Windows with existing price-path suite11PASS;
full parsed analysis equal. Tests preserve full denominator/unknowns, enforce
ownership/clean actual cash, reject duplicates and gaps, and prove cold pattern
indexing does not overwrite same-symbol/same-clock evidence.

Next: attribute the42native/no-attempt candidates through MARKET_JOB_RESULT,
market joins and signal publication records. Those ancillary audit kinds were
NOT stored in this index, which currently covers patterns/receipts only; don't
pretend they can be reconstructed from PENDING or a missing attempt. Preserve
the indexed price/source denominator while collecting only missing stage evidence.
Then distinguish legitimate non-executable opportunities from actual pipeline
loss. No economic replacement or full root repair established. Goal OPEN.
