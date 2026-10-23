# Local correction confirmation: result and decision

Predeclared contract successor_local_resume_contract_20261010.md, source seals
unchanged. Same 2,280 unselected first-cross events. This is an alternative
price-pattern diagnostic, not the complete native strategy or executable PnL.

Acquisition: 1,286 closed failures before confirmation, 416 source-censored,
212 level-contact confirmations (94 Long/118 Short), 366 no-level-contact
confirmations (159 Long/207 Short). Zero unavailable entry errors. No successful
outcome was used to select confirmation or parameters.

| 120m after each own reference | Original first-cross TP/SL | Local confirmation TP/SL |
|---|---:|---:|
| Level contact, 212 setups | 61 / 69 | 55 / 106 |
| No level contact, 366 setups | 157 / 61 | 87 / 192 |

Level-contact baseline:56 no-touch/22 censored/4 ambiguous; alternative:
15 no-touch/18 censored/18 ambiguous. No-contact baseline:117 no-touch/
30 censored/1 ambiguous; alternative:15 no-touch/38 censored/34 ambiguous.
Censored or untouched paths are not zero returns or losses. TP/SL are Public
OHLC geometric touches, not guaranteed fills, fees, net results or win rates.

Median confirmation delay:25m level contact,27.5m no contact. Median displacement
relative to original risk:0.313393R/0.689924R. Median full-correction risk relative
to original three-bar risk:0.746429/0.639309. Reducing the confirmation level did
NOT make the acquisition clocks uniformly early. Stop/target geometry also
changed: this is not an isolated timing-effect experiment. The strict old-peak
trial has different acquisition membership and cannot be compared causally by
aggregate counts alone. Future-confirmation grouping cannot gate first crosses.

Decision: do NOT promote this package. Neither strict peak recross nor this
single-candle local confirmation has demonstrated a root remedy. Do not keep
loosening thresholds until a winning subset appears. Next discriminate timing
from stop/target economics on matched identities, including original invalidation
before alternative entry; such a decomposition must not resurrect a stopped or
failed setup. Qualified entry economics remains OPEN, not implemented or solved.

6 local and same 6 Linux tests PASS; all 2,280 acquisitions,1,734 paired rows,
groups and source/implementation hashes parsed-JSON equal. First Linux harness
failed before producing a report because the tools package was not imported;
explicit import fixed the cold harness, not production. Successful retry verified.

Live read-only at 2026-10-10T11:09:49Z: feed and manager running with the same
09:32 start timestamps. Four reconciled positions PROTECTED_OPEN. Feed reports
DEGRADED/context_warming_or_unavailable, orders_enabled=false and publication
consumer_state=V4_DISPATCH_NOT_ACTIVE. Those SOURCE-layer fields do NOT establish
execution disabled. Subsequent authoritative check: V4 activation ACTIVE_DEMO,
orders_enabled=true; consumer has four FILLED reservations/four verified protected
opens. Exchange reconciliation position_risk/open_orders/open_algo_orders HTTP200;
each of four positions has one NEW reduceOnly MARK_PRICE stop and one TP, zero
wrong-side orders. Earlier commentary saying new orders disabled is withdrawn.
No order authority was changed by this research. Source-context missing list
contains six symbols; 522 admitted owners and 1,032 side contexts are present.

No production source/config, Collector, exchange orders, financial ledger,
network settings or service restarts changed. New cold tools and evidence only.
Goal ACTIVE; requested root correction remains incomplete.
