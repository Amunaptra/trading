# Successor current closure delta — 2026-10-11

Snapshot: 20:12:24 UTC, canonical updated 20:12:00 UTC. This is a fixed
observation, not a continuously refreshed result or an authenticated exchange audit.

## Result

All 204 previous eligible successor closures remain present with unchanged
identity, cash outcome, commission, entry and close clocks. Canonical DB parity
is OK. There are two new closures, both retained regardless of outcome:

| Symbol / side | Gross USDT | Commission USDT | Net USDT | Initial stop risk USDT | Net / initial risk | Outcome |
|---|---:|---:|---:|---:|---:|---|
| RVNUSDT long | 0.77229000 | 0.08009161 | 0.69219839 | 0.8237760 | 0.840275 | profit_lock |
| AEROUSDT short | 0.92115000 | 0.09859927 | 0.82255073 | 0.89010000 | 0.924110 | profit_lock |

New net +1.51474912 USDT; all 206 eligible successor closures net
**-46.58298894 USDT**. The separate 478-row all-engine canonical ledger is not
this cohort and its total must not be substituted. No new stop closure in this
delta. Two winners are not evidence of a repaired or profitable strategy.

## Ownership and policy proof

Both new canonical rows join to read-only SQLite reservation owners. Candidate,
plan hash, symbol, side, verified actual fill quantity and average price match.
The signal and execution source plans agree on identity. Gross minus commission
equals canonical net exactly. Initial risk uses original stop and actual fill,
not the subsequently moved profit-lock stop or leverage.

Both source policies retain SHA
291652e97cfc4901fa0605cfa61184879d776016d97f618f6c30295b889ff65f.
Native entry implementation retains SHA
c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224.
This establishes source-policy continuity, not absence of every other-layer change.
Consumer snapshot is ACTIVE_DEMO / orders_enabled=true. Process counters are
not account inventory, winning percentage or an authenticated protection audit.

## Verification and safety

Four regression tests PASS on Windows and NAS: exact cohort and money identity,
duplicate/missing membership rejection, owner identity/fill rejection, and
baseline/native/net drift rejection. Frozen snapshot V2 supersedes V1's wrongly
named null consumer fields. SHA pins and implementation hash are in the derived
JSON result. Read-only source access; no signed exchange request, financial write,
Collector change, service restart, execution config or live source change.

## Consequence for the root investigation

Do not turn these winners into a new admission gate, disable all shorts, or claim
the loss series was universally a broken profit-lock mechanism. Winning and losing
source cases must both remain in the denominator. The source economic cure remains
OPEN. Earlier diagnostics did not establish a positive continuation advantage;
technical order validity and a 2R target are not economic expectancy.
Next source-policy work must specify a genuinely different causal mechanism and
qualification before implementation, not re-fit another threshold on this already
inspected history. Current closures alone supply no justification to alter entry,
stop, TP, concurrency or leverage.
