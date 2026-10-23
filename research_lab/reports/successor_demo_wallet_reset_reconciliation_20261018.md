# Human-approved Demo wallet reset — reconciled, engine ACTIVE

Human approval: "yapalım düzelt sistemi", following explicit confirmation that
the Demo wallet was reset and positions disappeared. Host TrueNAS192.168.100.197,
project `/mnt/SlotEng/Project/trading`, manager `ix-trading-v4-manager-1`.

## Result

At2026-10-18 17:52:19.056UTC /20:52:19local the exact stale ZK reservation was
archived as **ACCOUNT_RESET_UNRESOLVED**, not CLOSED. Original candidate
`f4fa818f29516d651a61cd38c9a288b71f81f2fd4219a8e2c1df5af0bd0ddae1`,
entry247571896/6828qty and original source/intent/protection/failure evidence
remain unchanged. Added human-reset incident/evidence with unknown cash,
exit_fill_verified=false, strategy_evaluation_eligible=false. No invented exit
order/price, zero-PnL close or strategy stop. Permanent candidate primary key
remains, preventing the original candidate being submitted again.

Consumer automatically returned to **ACTIVE_DEMO/ordersON**, active reservations0,
actualPID1264621 unchanged, epoch1792325588578 unchanged. No restart or activation
flag change. UI read shows0positions/0orders, currentcleanclosed0/net0. Quote
connections live; observed freshquotes437, not a claim all symbols continuously
fresh or all future signals eligible. First natural post-repair entry/protection
acceptance remains pending; no forced test trade was opened.

## Safe exception, not a weaker automatic exit rule

The unchanged automatic recovery correctly refused to manufacture a conserved
exit after the wallet reset. It could not find an exclusive verified external
exit. The approved one-shot `tools/reconcile_demo_wallet_reset_20261018.py`:

1. Acquires the exact existing V4 writer flock, no alternate lock/inode/permission
   change. First root append-open was rejected by Linux protected_regular and a
   busy-lock attempt refused safely before ledger mutation. Corrected to read-only
   open of the same existing lock, bounded20s wait. Linux mutual-exclusion tested.
2. Checks fresh recovery pause and exact sole active owner/entry/source hash.
3. Backs up reservations via SQLite backup API, verifies integrity and exact
   original owner restoration/identity, preserves full before payload.
4. Obtains **two fresh authenticated whole-account Demo reads** under the lock:
   no nonzero positions, no normal or Algo orders, one-way mode, plus exact ZK
   BOTH position zero. Any stale/incomplete/nonempty/mismatched evidence refuses.
5. One FULL-synchronous SQLite transaction compare-and-swaps only that FILLED
   owner into the administrative unresolved tombstone with audit annotation.
   No other owner is released. Repeated same operation is idempotent; conflicting
   operation refused. This is not an automatic rule for future wallet resets.

Binance skill security/environment boundaries used: existing Demo-only transport,
signed credentials never moved/logged. The repair wrapper denies every non-GET
exchange call. Authenticated GETs were made for this approved reconciliation;
**no POST/DELETE, entry, close, stop/TP or leverage write** was made by the repair.
No hot consumer/gateway/ledger implementation, source threshold, risk config,
canonical evaluation policy, Collector or unrelated App changed.

## Backup and verification

Backup `/mnt/SlotEng/Project/trading/backups/human_demo_reset_20261018T175211Z`:
`reservations_before.sqlite3`, `owner_before.json`, `prepared_reset_evidence.json`,
`committed_reset_receipt.json`, scoped reconciliation/rollback script.
Original owner SHA256 `9b10dff058204661a4ad348b57a468f875753b72314d4c1cf67c447c6e83f171`;
after owner SHA256 `75c870bf9b0a94f3be0765cf56ddd5156b9dd4640a0f52e9f7be27a86757d0cc`.

Cold tests:6localPASS plus Linux-lock test skipped on Windows;7actual manager
imagePASS/0skip. Test coverage includes exact identity, no new cash/closure,
source preservation, idempotency, stale/non-Demo/nonflat/orders refusal, sole
owner and actual flock exclusion.

17:53:29UTC bounded capture retains45owners=41CLOSED/3EXPIRED_UNSENT/
1ACCOUNT_RESET_UNRESOLVED,0active. Capture SHA256
`f3019459915bfde4c064cf9c9f9bead4570a3c1c9c377ec1758a79693a08cb6d`.
Cold capture utility's state allowlist extended ONLY to retain the new unknown
record; old reader backed up as `capture_reader_before.py`. No hot-path change.
Original sealed full-ledger prospective reader remains unchanged: ZK explicitly
retained as OPEN_OR_UNRESOLVED_ENTRY/cashnull, not removed from entry denominator.
Phase ACCRUING, two previously disclosed audit-file drift flags remain; no
rebaselining or claim of complete cohort economics.

Risk/settingsSHAa5e4ec... and canonical evaluationSHA59fcad... unchanged. Current
clean UI epoch remains15:32:05UTC; reset does not move it or wipe past results.
Economic cause/cure goal OPEN,18–25Oct sealed window/26Oct reporting unchanged.
Artifacts `data_lake/research/successor_wallet_reset_20261018_v1/`.

## Rollback — prepared, NOT executed

Inside the existing manager container, with root only for protected backups:

```text
sudo -n docker exec -u 0 -e PYTHONPATH=/srv/ai-server/trading -e PYTHONDONTWRITEBYTECODE=1 ix-trading-v4-manager-1 python /srv/ai-server/trading/backups/human_demo_reset_20261018T175211Z/reconcile_demo_wallet_reset_20261018.py --execute --rollback /srv/ai-server/trading/backups/human_demo_reset_20261018T175211Z
```

It requires fresh account-flat/order-empty evidence, no active reservations and
exact after-owner hash; restores ONLY that row from the verified backup, not the
entire live DB. Restoring it reinstates recovery-required state on the next normal
cycle. Never run a whole-database restore over new trades. No rollback exercised
on live to avoid undoing the approved recovery.
