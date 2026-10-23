# Successor Demo preparation recovery — 2026-10-05

Authority: TrueNAS 192.168.100.197, /mnt/SlotEng/Project/trading. Demo only.

## Root cause and scope

Six natural plans after the earlier quote fix reached preparation, not orders:
two lacked a genuinely post-plan fresh quote, three hit the unchanged 20 bp
Demo spread cap, one suffered ReadTimeout. Rules/fees/brackets were queried
before account reads, adding independent network delays serially. A fixed
400 ms quote wait rejected even when some original signal time remained.
The main UI also always said observation mode despite ACTIVE_DEMO authority.
Historical spread prices were not recorded; their exact values cannot be
reconstructed from today's quote samples. No strategy threshold was loosened.

## Minimal change and ownership

Consumer starts seven independent fresh preparation GETs concurrently. A
thread-local read deadline permits one retry only for transient GET timeout/
connection failures or HTTP 502/503/504; a failed session is discarded and the
read is re-signed. HTTP 429/auth/permanent errors do not retry. Unscoped lookup
and recovery reads, ALL exchange POST/DELETE writes retain one attempt.
Read timeout: up to 0.7 s connect / 3 s read, bounded by remaining read window.
This is an HTTP timeout budget, not a hard scheduler wall-clock guarantee.
Original plan expiry remains authoritative at binding, reservation and dispatch.

Demo WS waits up to 1.5 s only inside the original window. When a fresh
post-plan WS quote is unavailable, at most one new Demo bookTicker GET recovery
operation is allowed, with the same bounded GET retry policy. Its successful
network-attempt START is the conservative observation timestamp, not retrieval
time. It must still be post-plan and <=2 s old. No public fallback, no cached
timestamp rewrite, no expired candidate replay. Recovery is marked explicitly
DEMO_REST_FRESH_RECOVERY; failure remains a visible rejection. Disconnect still
clears cache and reconnects with bounded backoff.

Fresh compact status exposes read retries/deadlines and categorized WS rejected
events. Last eight durable attempts expose reason, phase times, bid/ask, spread
and quote path/age. UI uses this independently verified V4 Demo authority, not
NONE-authority research data. UI does not call Binance or scan cold history.

## Verification and acceptance

98 Linux regression tests passed, including expiry, stale-price rejection,
no write retry, seven-read concurrency, protection and reservation contracts.
Node real-renderer tests pass for active/paused/stale/missing authority, escaping,
expiry and source disconnect. An older UI wording test expected the removed
"Eleme nedenleri" heading; the same heading was absent before this change.
It is not a new regression; its source wording expectation needs separate upkeep.

Controlled synthetic ETH SHORT test injects one LOCAL safe-read timeout and
one LOCAL missing-WS condition into the test process only. Actual Demo reads,
entry, SL/TP, ownership-checked reduceOnly exit and cleanup remain real.
Evidence: research_lab/reports/successor_read_recovery_controlled_demo_20261005.json
and successor_read_recovery_verified_20261005.json. Synthetic results do not
prove strategy edge and stay outside the clean natural evaluation cohort.
Consult the JSON proof for exact timestamps and whether final acceptance passed.
Natural post-fix execution is not claimed until a new real plan passes.

Acceptance PASS at 18:50 local: ETH entry16815354268 (97.74972 USDT) filled
6,925 ms after close. SL algo1000000230012892 and TP1000000230012896 verified
by8,496 ms. Local read-timeout injection retried once; both quotes used marked
fresh Demo REST recovery (final quote age289ms, spread11.85183bp<20bp). Owned
exit16815354304, exchange flat and zero remaining test orders verified. Original
activation policy restored unchanged, live UI ACTIVE_DEMO/orders_enabled=true.
Source is separately DEGRADED for1000000BOBUSDT missing context:63/64ready.
This single-symbol source gap was not repaired or hidden by this change.

## Deployment / rollback

Initial code/policy backup: backups/successor_read_recovery_20261005T153935Z.
Exact successor consumer child refresh only; UI gunicorn worker HUP. No App,
manager, feed, Collector or other-project restart. Source64, risk max10/100 USDT/
5–20x isolated, original15 s TTL, 2 s quote freshness, 20 bp spread cap, source
entry policy, protection/dispatcher/ledger core and evaluation epoch unchanged.

For rollback: pause new Demo entries under shared V4 write lock; establish no
unsafe active reservation and reconcile exchange ownership before child refresh.
Restore only backed-up code/UI files, preserve live SQLite/event/evaluation state,
refresh exact consumer, HUP UI workers, verify fresh Demo protection/status then
restore the initial activation policy. NEVER restore an evidence ledger over live
reservations, reset evaluation or retry an unknown write to force success.

Remaining risk: real Demo latency, spread, basis, missing context, or original
expiry can legitimately block an entry. These fixes do not guarantee a signal,
economic profit or zero exposure during an exchange/network outage.
