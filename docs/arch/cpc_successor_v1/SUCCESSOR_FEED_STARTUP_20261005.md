# Successor feed startup incident — 2026-10-05

## Result

Restart policy fixed, but signal-source recovery NOT complete. Only the entry
App was touched. Collector, manager, UI, other projects, risk/strategy policies,
membership, reservation ledger and evaluation history were preserved.

## Evidence and ownership

TrueNAS192.168.100.197:/mnt/SlotEng/Project/trading, SSH Selcuk.
Physical4x8GB DDR4, OS31.283GiB, configured2400MT/s. No current-boot memory/OOM
errors, ZFS healthy. This does not certify RAM with a stress test.

The source App trading-entry-v2 was STOPPED after shutdown(exit0, noOOM), with
on-failure:3. Exact live Compose backed up with restrictive permissions, then
only services.feed.restart changed to unless-stopped through middleware.
app.update165 SUCCESS; app.start167 SUCCESS. Container then repeatedly exited:
coverage_current_public_membership_changed_reprepare_required.

Read-only canonical Public universe diagnosis:522 symbols, age145035ms;
host REQUEST_WEIGHT limit2400 equals stored limit2400. The sole missing selected
symbol is1000000BOBUSDT, raw market statusSETTLING, contractPERPETUAL, quoteUSDT.
Delivery timestamp1791190800000. This is not a universe-hash-only mismatch:
the startup code requires every selected name to remain Public-trading eligible.
One invalid selected name therefore stops the entire64-symbol worker at boot.

app.stop trading-entry-v2(job170) contains the loop. Final AppSTOPPED, no source
freshness claimed. V4 consumer still ACTIVE_DEMO/orders_enabled=true, but this
is order permission, NOT proof of fresh source generation. Other container
owner snapshots and sealed code/config hashes match the before capture.

## Next phase

Obtain direction for changing the retained cohort: remove or replace settling
member, then reseal membership and the Demo consumer binding coherently.
Preserve all surviving symbol ownership, live reservations and strategy policy.
Do not ignore the global startup check without per-symbol eligibility control,
manufacture orders, re-stamp old plans, widen15s expiry or force a trade.

## Backup, commands and rollback

Backup:backups/successor_feed_startup_20261005T205212Z.
Evidence:research_lab/reports/successor_feed_startup_blocked_20261005.json.
Host tool:tools/repair_successor_feed_startup.py; modes inspect,repair,status,
start,verify,blocked,rollback. Diagnostic runs inside manager using PYTHONPATH
and tools/diagnose_successor_feed_boot.py; only canonical reads.

```bash
sudo python3 /mnt/SlotEng/Project/trading/tools/repair_successor_feed_startup.py status --backup /mnt/SlotEng/Project/trading/backups/successor_feed_startup_20261005T205212Z
sudo python3 /mnt/SlotEng/Project/trading/tools/repair_successor_feed_startup.py rollback --backup /mnt/SlotEng/Project/trading/backups/successor_feed_startup_20261005T205212Z
```

Rollback restores only the prior App Compose. It does not restore or erase
any ledger/history or start an invalid feed. Cold reboot not tested; policy
configuration alone must not be presented as verified reboot recovery.

## Entry interval evidence

Prior18:50 read-recovery patch produced a natural SAND short at19:05:09.726;
SL verified19:05:11.004, TP19:05:11.331, later ledgerCLOSED. Five additional
attempts:four Demo spread violations, one Public-Demo basis violation; none
expired. This proves a natural execution/protection chain, not profitable edge.
Closed5m decision timeframe,1h/4h context and15s entry deadline are separate from
actual intervals between trades. Source64 is not the full Public universe.
More RAM neither expands scope nor repairs illiquid Demo books automatically.
