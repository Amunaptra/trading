# Frozen 100 natural closures: independent exchange-fill audit completed

## What is now established

The original 100-candidate cohort used for entry/root analysis is exactly the
cohort in this audit. All 100 canonical gross PnL, commissions and net PnL
excluding funding match independently read Binance Futures Demo owned-order
and exact-order fill evidence.

12 previously audited cases were reused from the immutable 2026-10-09
exact-ID proof (48 authenticated GETs). The remaining 88 cases were newly
queried with 352 authenticated GETs on 2026-10-10. This is NOT a claim of
100 new audits or 400 new requests. Cached and new evidence origins are
explicit per row; prior proof SHA and frozen cohort SHA are recorded.

52 stop exits have v4stop client IDs, 32 profit-lock exits have v4pl IDs,
and 16 target exits have v4tp1 IDs. No outcome-to-owned-exit-prefix mismatch
or external/manual exit identity in this frozen group. This says nothing
about operator interventions in other cohorts or future account activity.

Actual exchange totals:

- Gross realized trading PnL: -14.10728500 USDT.
- Commission: 8.62916506 USDT.
- Net excluding settlement funding: -22.73645006 USDT.
- Long net: -8.03830211 USDT; Short net: -14.69814795 USDT.

The net loss is real, not explained away by UI accounting or external exit
misclassification. Commission worsens it, but gross PnL is already negative.
This does not establish flawless order latency, tick-price/trigger behavior,
funding settlement, or the profitability of removing profit-lock. It does
not prove individual market causes from order identities alone.

## Verification and operational safety

The new tool reads the frozen cohort, then uniquely joins CLOSED owner records
by candidate and plan hash using SQLite read-only mode. New order comparisons
check exact client/order identity, symbol, side, FILLED state, executed quantity,
BOTH position side and appropriate reduceOnly state. Exact-ID fills must be
complete, unique and USDT-fee denominated; entry and owned exits must balance.
The previous 12 cases retain their original audit scope rather than silently
claiming the newer comparator was applied to responses not retained there.

4 local and the same 4 Linux regression tests pass: true zero fees, missing
responses, wrong client/hedge/reduce state, partial/duplicate fills and fee
mismatch. Downloaded raw responses for all 88 new cases independently replay
locally to the same comparison fields, not merely the same pass flag.

Transport is locked to GET plus Demo base plus order/userTrades endpoints.
No POST/DELETE, no runtime/config/ledger writes, no Collector or service changes.
Binance skill safety rules were used. NAS CLI is absent; the existing approved
Demo transport was used without installing software or copying credentials.
This fallback does not introduce a second financial execution path.

Report SHA256: af6fb9ae145c02e727d0d479d29454c3117e5a39fe6b3b13fc17018eeb570e23.
Raw new responses and implementation/test are retained in the cold data lake.
No live policy was changed. Document publication keeps timestamped backups.

## Consequence for the root remedy

The old 88-case independent-fill evidence gap is closed. Investigation should
not return to speculative missing-close/fee/foreign-order explanations for
this cohort. Combined with 41/52 stopped trades having Demo mark MFE upper
bounds below 0.5R and the unchanged price-layer longitudinal results, the main
work remains source-level entry/setup modeling, not replacing protection.

The known source contract observes hourly range crossing and coordinate retest,
but does not establish economic base qualification or stable market impulse
freshness. That weakness is source-proven; the exact profitable replacement
is NOT proven. Earlier compression, delayed confirmation, ancestry veto and
blanket profit-lock removal proposals must not be recycled as validated fixes.
The root remedy and its forward economic validation remain open. Goal ACTIVE.
