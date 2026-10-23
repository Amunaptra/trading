# Original394: sealed ownership, not presumed execution failures

## Current read-only lifecycle snapshot

Exact original394structural-pass candidates queried in reservation schema2 with
mode=ro/query_only and one short transaction. No ledger constructor/migrations,
exchange request or runtime write. Snapshot time is CURRENT, not historical state
at the source archive head. Frozen query replayed locally, ALL394results byte
identical to NAS. Stored identity checks are not independent response signatures.

| Scope | Candidates | Current durable state | Recorded positive fills |
|---|---:|---|---:|
| Original170 closure cohort | 170 | CLOSED | 170 |
| Outside original170 | 2 | CLOSED | 2 |
| Outside original170 | 2 | TERMINAL_ZERO_FILL | 0 |
| Outside original170 | 220 | No reservation observed | Unknown, not presumed zero |

All174owners match sealed plan/candidate/side/close/membership/policy, original
fixedSL/TP/frozen breakout, binding seal and exact ARCHIVED join_evidence_id.
All172closed owners additionally have matching recorded fill intent and order
IDs, positive executed quantity and fill_verified. There are no open owners
among these394 at snapshot time. Do not generalize this to today's global account.

Original source close is not the signal draft's joined-public VWAP; those may
differ intentionally. Fixed originalSL/TP are preserved. No source-drift defect
found in this ownership comparison. Current canonical read-model parity isOK;
its471total records are NOT the native394/172/170 cohort or a profitability score
for this population. No old/other-engine records mixed into these counts.

## The220 unreserved sources, with historical boundary kept explicit

Original archived join statuses:
- 83 WAIT_MARKET_GEOMETRY:existing cost/remaining-payoff feasibility refusal.
- 36 no valued join:original market capture jobs unavailable.
- 5 join UNAVAILABLE.
- 96 ENTRY_MARKET_WINDOW_OBSERVED:passed original public market join, no current
  durable reservation found.

These counts reconcile270original marketpasses=174owned+96unreserved. The174
links are validated by exact join hash. For absent owners a stored join status
does not prove draft publication, consumer observation or a specific refusal.
Do NOT call all220 lost orders or invent expiry/position-limit/recovery reasons
from the current8recent consumer attempts. Consumer rejection before reserve is
not stored by the reservation DB; absence alone is not a terminal rejection.
Next use original publication/failed-draft records, not retrospective assumptions.

## Two filled closures excluded from the clean170 economic sample

EDUUSDT short and SEIUSDT long are canonical evaluation_eligible=false with
evaluation_reason=EXECUTION_INCIDENT. Thus172owned CLOSED vs170clean is not a
missing closed-UI row, an unclosed trade or a hidden unfilled candidate. Preserve
both exclusions and their cash accounting rather than silently adding them into
the clean strategy denominator or erasing the real cash effects.

EDU canonical net +2.02878000USDT;SEI -5.33322384USDT. Their net sum is
-3.30444384USDT;clean170 -43.21780163 plus these2 gives -46.52224547USDT over
this172subset, excluding the separately recorded later funding adjustment.
Canonical funding-adjusted as-of totals are not mixed with original stored net.

Both retain recorded STOP_MARKET and TAKE_PROFIT_MARKET orders. Incident stage
VERIFY_CONSERVED_OWNED_EXITS has ConnectTimeout(EDU)/ReadTimeout(SEI);EDU also
has flat-cleanup ReadTimeout. These are historical inability-to-verify flags,
NOT evidence the original protections were absent or timeout caused the loss.
No claim that current connectivity is broken follows from these old records.

SEI entry .0672000, recorded stop trigger .0667, exit average .0636561,quantity1483.
Trigger-price gross risk .7415USDT; actual realized gross loss5.2556USDT. Exit
price displacement accounts for approximately4.5141USDT of that difference.
Reserved max_loss1.0937125USDT is an estimate, not a guaranteed MARKET fill cap.
Stored native stop creation was about1.8seconds after entry; this is not proof
of a stop submitted only at exit. An active MARKET trigger does not guarantee
trigger-price execution. The actual binding/exit/liquidity reason for this loss
needs its own original Algo/child-order and quote evidence; do not blame the read
timeout, tighten a source stop or switch safety stops to unfilled limit exits.

## Source versus downstream selection implication

Previous394source paths and original170closures have different populations and
economics. This snapshot now removes an OPEN-owner explanation within the394:
all172recorded fills are closed, twoincident closures explain the170difference.
But96public-passing unreserved sources still lack a verified downstream terminal
reason. Until publication/consumer lineage is established, no attribution of
the source payoff contrast to queue/resource selection is justified.
The71actual stops with adverse original Public paths remain; neither the2incident
records nor the96missing reservations explain away that entry-quality failure.
Economic cure OPEN. No gate, signal, SL/TP/risk/config/Collector/service change.

## Verification / publication

Eight local/sameNAS tests PASS:source vs joined reference,missing owner doesnot
inventreason,changedSL,wrong joinhash,bindingseal,orderID,oldcohort/currentstate,
canonical closed-row plan identity. All stored canonical closure identities match.
Complete394row/group result local frozen replay byteidentical:
4e09fbf05e604f4e65e90ff2c56c4582288c510ca12f4ff9252e3f986e429bf5.
Scoped query snapshot SHA3a1d056f8143d9d22de052bca172a2b40d7bf911370939a748928cc4544e87eb.
No repeatarchive scan or exchange API. Cold native_owner_lineage_pack_v1 only.
Native source remainsc9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224.
Ops-only docs merged with backups/unrelatedsections preserved; snapshot/source
facts are frozen and never imported as live decisions. Financial rollback none;
document restoration from publication backup if required.
