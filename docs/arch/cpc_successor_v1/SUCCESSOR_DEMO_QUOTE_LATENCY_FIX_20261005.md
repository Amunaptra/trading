# Successor Demo preparation repair — 2026-10-05

Authority: TrueNAS192.168.100.197, /mnt/SlotEng/Project/trading.
User authorized fixing the post-clean-start no-execution defects. Demo only.

## Evidence and root cause boundary

NEAR plan was published15:15:06.966 local, rejected15:15:12.666 with
demo_binding_fact_stale_or_future, before its original15:15:14.999 expiry.
REST quotes were stamped at request START; a response exceeding2seconds could
therefore already fail the quote freshness check on arrival. Exact historical
NEAR RPC time was not retained. BR/SAND rejection causes remain unproven; do
not attribute those two to this same error without evidence.

Read-only TrueNAS Demo WS probe: BTC/NEAR book event ages144–174ms.
Preparation read probe: cold prerequisites2326ms/account974ms, warm924/304ms;
WS quote reads0ms, true exchange event ages163/354ms. These are measurements,
not latency guarantees. No freshness-cap or original deadline relaxation.

## Minimal change

Consumer starts one64-symbol Demo bookTicker connection. Only the Demo host
wss://demo-fstream.binance.com/public/stream is permitted by the implementation.
Latest quote map is bounded64; event, transaction and reception times are
retained. observed_at uses the oldest actual event/transaction/reception time,
never retrieval time. Stale/future/malformed/crossed/reordered/CM/out-of-scope
events rejected. Both existing post-plan timestamp and2s freshness rules stay.
A maximum400ms wait can obtain a genuinely post-plan event; never extend the
signal TTL. Missing current Demo price rejects explicitly, no Public fallback.

Disconnect clears all quotes; automatic reconnect/backoff1–30seconds starts a
new generation. Status exposes connection, fresh symbol count and errors.
No new order writer, plan generator or Collector dependency introduced.

Every naturally consumed candidate now records identity, status/reason and
phase durations in runtime/successor_attempts_v2.sqlite3. It is independent of
reservation SQLite, JSONL/DuckDB financial history and strategy evaluation.
Writes occur AFTER preparation/dispatch/protection, never ahead of entry.
Only8 compact summaries enter the bounded status snapshot; full evidence is
indexed by candidate in SQLite. Recovery results do not overwrite entry
results. Latest128 attempt identities are restored on consumer restart to
avoid silently retrying a recently rejected plan. Original ledger submit/exit
claims and unknown-outcome no-resubmit rules unchanged.

Files: successor_demo_consumer_v2.py, successor_demo_gateway_v2.py,
src/successor_demo_quotes_v2.py, src/successor_attempts_v2.py and scoped tests.
Execution activation, source strategy/geometry, membership64, max10 positions,
100USDT notional,5–20x isolated, original15s TTL and2s quote cap unchanged.
Dispatch/reservation protection cores verified by hash. No mainnet operations.

## Verification

76 scoped Linux tests PASS, zero skips. Local43 PASS, one Linux test skipped
on Windows. Synthetic real Demo test ETH short at15:55local:

- Entry16815217847 FILLED0.036ETH,97.53228USDT,2709.23 price.
- Entry3824ms after original5m close, inside original15000ms expiry.
- SL2736.33 algo1000000229870417 and TP2655.04 algo1000000229870422
  authenticated and verified; both available5336ms after close.
- Owned reduceOnly exit16815217893 FILLED, flat authenticated; both owned
  protective orders cancelled and cleanup verified. Test is synthetic and
  excluded from strategy evaluation, not a claim of economic edge.

Proofs: research_lab/reports/successor_quote_fix_controlled_demo_20261005.json,
research_lab/reports/successor_quote_fix_verified_20261005.json.
At15:58local: ACTIVE_DEMO/orders_enabled=true, connection64,61 fresh quotes,
exchange positions0/reservations0. Fresh count is instant and may vary with
quote activity; nonfresh quotes are not allowed for entries.
Natural post-fix execution remains to be observed, not falsely declared passed.

## Deployment and rollback

Initial backup: backups/successor_quote_fix_20261005T125258Z. Intermediate
snapshot backup125605Z preserves the first deployed revision; final bounded
dedupe restoration uses checked snapshot130018Z. Deployment helper
tools/deploy_successor_quote_fix.py pauses under the shared V4 write lock,
checks preimage hashes, installs only declared files and refreshes only the
exact consumer child. Manager/App/UI/Collector not restarted.

Rollback: pause Demo entries under the same write lock; ensure no active
unknown or unprotected reservations; restore the original consumer/gateway
and existing batch test from initial backup, refresh exact consumer child,
verify then restore the original activation. New unused helper files and
attempt DB may remain as evidence. Never restore reservation SQLite over
the live ledger or erase financial history. Do not reset evaluation epoch.

Remaining: legitimate strategy/market rejections still possible; no proof that
every market move is tradeable or strategy expectancy is positive. One source
symbol1000000BOBUSDT lacked context at the initial check; this is separate
from the prepared NEAR Demo quote rejection, not an explanation for all64.

Primary endpoint reference:
https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/general-info
and official USD-M Public stream reference (individual bookTicker).
