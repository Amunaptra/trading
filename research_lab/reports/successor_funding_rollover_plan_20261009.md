# Funding rollover: cold-path migration contract

Status: pagination component STAGED, not installed. Full rollover NOT complete.

## Evidence and ownership

Canonical trading:192.168.100.197:/mnt/SlotEng/Project/trading.
SQLite reservations owns entry/exit identity and quantity. Binance income GET
owns funding transactions. Current latest.json is a15min cache, not durable
funding history. Canonical closed net PnL remains funding-excluding.

Current collector rejects ALL refreshes when oldest verified entry is over30days;
1000-row response is incomplete. Thirty days is a local bound, not documented
Binance retention. Official income history documentation supports page/limit,
maximum1000 rows and lastthree months:
https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/account#get-income-history-user_data
Demo retention behavior beyond existing history still requires actual evidence.

## Staged component

tools/successor_income_pages.py: fixed inclusive start/end on every page;
defaultmax4pages (maximum16),12s inter-read budget, no request retries,
bounded rows, lossless integer transaction identities, exact FUNDING_FEE/USDT,
window validation. Only a short/empty tail proves query completion. Full final
page, repeated/overlapping page, malformed data, failed read or expired budget
returns no complete result. Caller still requires a hard outer process deadline
because an injected GET may block; this function does not pretend to interrupt it.
Each page costs30 IP weight per official docs; default upper bound120.

33 actual Linux testsPASS0skip/networknone/read-only canonical mount.
Backup successor_income_pages_stage_20261009T110323Z includes staged sources,
test log, exact boundary before/after hashes. Initial110305Z harness failure
(_NamespacePath.insert absent) preserved; no install or weakened test.
33 Windows tests alsoPASS. Existing reconcile/projection tested unchanged.
No exchange requests, financial writes, restarts or activation edits.

## Remaining implementation (do not substitute narrower coverage)

1. Add a separate durable cold funding SQLite journal, not ownership database.
   Transaction key(environment,incomeType,tranId); exact income/time/symbol;
   complete covered intervals and immutable receipt hash/provenance. One
   transaction commits all events plus interval; partial page/failure commits none.
   Conflicting repeat identity fails closed, never overwrites economic evidence.
2. Seed from exact complete current receipt while ownership is still within
   observed API history. Preserve unallocated/ambiguous events. No broad report
   scans or old JSONL in hot path. Explicit missing coverage is NOT zero.
3. Incremental overlapping recent query with fixed end time and paginated tail;
   merge only complete intervals. Older overlapping receipt events deduplicate
   exactly. Do not reset historical totals at rollover or relabel old receipt
   timestamps as a new exchange observation.
4. Projection requires continuous interval coverage for each exact entry/exit
   owner. Existing closed-owner history survives rolling-window eviction;
   changed/reopened/overlapping/manual owner evidence is revalidated, not trusted
   from old cache. Retained historical verification is distinct from fresh as-of
   settlement and must be displayed with true evidence timestamps.
5. Inject crash before/after journal commit, timeout/page truncation, duplicate
   conflicts, no-event interval, >30days history, APIretention gap, changed owner,
   concurrent refresher and disk-full tests. Preserve current5min single-flight
   and20s outer deadline, bounded read-model publication, canonical PnL unchanged.
6. Stage actual receipt parity; then exact-preimage cold-only deploy with rollback.
   Code rollback retains journal evidence, never restores financial ownership or
   rewrites closed rows. Canary signedGET must prove Demo page semantics before
   increasing recurring request load. No changes to order hot path/Collector.

Full stability also still requires intermittent DNS cause/remedy and actual
partial/race/10fresh/outage acceptance. No total goal completion claim.
