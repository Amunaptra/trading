# 2026-10-19 — Legacy management writers now respect successor recovery ownership

## Live result

Two independent legacy V4 management paths ignored the unresolved successor
emergency claim. After the consumer repair they continued sending `v4stopfix_`
stop attempts, `v4pl_` MARKET/LIMIT closing attempts and reinstating the canceled
`v4tp1_BOMEUSDT_e69a4d562059` TP. Therefore the earlier consumer-only repair was
incomplete. The consumer pause was not an account-wide write fence.

Fixed on TrueNAS192.168.100.197, root `/mnt/SlotEng/Project/trading`, manager
`ix-trading-v4-manager-1`. Current installed paths:

- `execution_layer_v4/src/successor_management_hold_v1.py` — bounded read-only
  existing reservation ownership lookup; no additional reservation/claim/daemon.
- `execution_layer_v4/protect_position_once.py` — check before client creation,
  wrong-side cancellation, any protection POST or fallback.
- `execution_layer_v4/profit_lock_mirror_once.py` — check before TP-capture,
  rejected-algo recovery, stop management or any closing branch for that symbol.

Only an active unresolved emergency owner holds automatic management. Healthy
owners and unrelated symbols retain their previous behavior. A verified durable
rejection resolution is not permanently disabled. Existing claims, original
intent, incident, risk policy and reservations are unchanged. Database errors
are explicit `successor_owner_read_unavailable`, never silently treated as clear.

## Tests and deployment evidence

- Actual manager image: **61 tests passed, 0 skips, 0 errors/failures**; network
  and production writes denied. Includes both real writer functions, consumed
  claim, unchanged DB bytes, legacy metadata bypass, different symbols, healthy
  and terminal owners, broken/missing successor DB, verified-resolution path,
  stop-move, duplicate ACK, read-preparation, fee, TP2 and Unicode regressions.
- The retired test-only duplicate-ACK loader is absent from the image; its
  `MODULE` fixture was explicitly bound to the exact staged protection module.
  Test logic was not skipped. Retired CPC single-target contract tests from the
  local tree are not claimed as passing; unrelated old-contract failures were
  not patched to make this repair green.
- Preimage comparison proved the two staged legacy sources differ from live
  sources only by the reviewed hold insertion (not an unrelated local overwrite).
- Backup: `backups/successor_management_hold_20261019T172314Z`.
- Deployment SHA256:
  `b2cff64337c07b170309b73fc6102fa002e950e16fb9eccc9aa65d19c142a7a1`.
- Live-proof SHA256:
  `493d4fd363928a9b893e189aaa4d4514e21b83c2b6d004596932c8441011bd1c`.
- Existing manager write lock used; atomic source replacement, source compilation,
  timestamped source/config backup. No App/Collector/consumer restart, no ledger
  edit, settings/activation unchanged. Consumer PID1451224/epoch1792429510807.
- Installed functions were invoked on actual BOME ownership with network denied;
  both returned `successor_emergency_owner_recovery_hold` before exchange writes.
- Subsequent NATURAL manager snapshots confirm the same reason:
  protection17:27:42UTC and profit-lock17:26:59UTC. Bounded 256KiB write-event
  tail since install shows only our authorized BOME batch cancel, **no new
  automatic stop/TP/closing POSTs** in that observed interval.

This is an execution ownership fix, not a volatility/entry/exit threshold patch.
It does not itself prove Binance can execute a closing order.

## BOME recovery still blocked at venue

Official `DELETE /fapi/v1/algoOpenOrders` symbol=BOMEUSDT was attempted once,
journaled before sending, under the same lock. Adapter permits only this exact
Demo cancel; the production transport allowlist was NOT widened. Before cancel,
normal open orders were empty and every visible conditional order was SELL,
reduceOnly/BOTH. Response200; post-cancel open algo list empty.

Yet exact lookup of original stop1000000246666931 still reports TRIGGERING,
actualOrderId empty. Position remains162919long, entry.0006123, Mark.00060280,
unrealized−1.54773050USDT at that observation. **No verified working SL or TP**
after batch cancellation. Previously restored/recreated TPs are now canceled;
do not reuse the previous handoff's NEW-TP statement as current truth.

Evidence: `backups/bome_algo_batch_cancel_20261019_v1/proof.json`.
No new closing POST followed the still-unresolved original parent. Repeating
definitively failed operations with changing IDs is not a safe recovery plan.
No ordinary MARKET without reduceOnly, wallet reset, claim reset or fake flat
ledger state was used. The original venue internal cause is not proven.

The user says manual closing also fails. A separate Futures Demo account reset
may be the next recovery route, but must not be called a normal fill or a proven
fix in advance. It may change virtual balances/positions and requires explicit
user approval. Approval question sent; **not yet approved/executed in this report**.
Real funds and Spot are outside scope. If reset is chosen, preserve evidence,
keep entry pause, validate account + old parent/visible orders and retain the
incident as technical/reset/unresolved rather than natural strategy performance.

Official references:

- [Symbol-scoped algo cancellation API](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade)
- [Demo account reset and limitations](https://www.binance.com/en-KZ/support/faq/detail/9be58f73e5e14338809e3b705b9687dd)

## Research continuity / next reader

Original sealed18–25OctoberUTC / reporting26OctoberUTC remains unchanged.
New financial execution amendment is explicit; no claim of economic improvement.
No old close records deleted or scanned again. Cold delta after17:10 shows
0newclosed,82CLOSED/1FILLED/8EXPIRED_UNSENT/1TERMINAL_ZERO_FILL/
1ACCOUNT_RESET_UNRESOLVED retained; canonical958/958 parityOK.

NEXT host capture:
`/tmp/successor_post_clock_epoch_20261017/heartbeat_20261019T1727_hold_v1.json`,
SHA256 `47a61708567fd056cbbbdaec0f22633d376d53480ff5135e108f424c8516cded`.
Actual capture17:27:28UTC. Updated host cold reader
`/tmp/capture_successor_delta_after_evidence_20261019.py` requires ALL:
`--approved-capacity-repair --approved-execution-repair --approved-management-hold`.
It validates pinned deployment/live receipts and correctly reconstructs the
in-memory preimage chain when the previous delta already includes a repair.
It never rolls back production files, reads whole archives or changes the seal.

Rollback: restore ONLY the three backed-up sources under the same V4 lock;
terminate any already-imported exact one-shot manager child if needed, leave
consumer/config/ledger unchanged. Rolling back reenables interfering behavior
and does not solve the venue issue; do not do it automatically.

Goal remains incomplete: no actual BOME closing fill or authenticated flatness.
