# Approved settling-symbol exclusion — local 2026-10-06 / UTC 2026-10-05

## Outcome and boundaries

TrueNAS192.168.100.197:/mnt/SlotEng/Project/trading. Source App RUNNING with
63symbols; V4 and UI match this cohort. Demo ACTIVE_DEMO/orders_enabled=true,
CURRENT_OUTBOX_VALIDATED. BOB removed only on explicit user approval, no replacement.
This restores startup and decision flow, not proof of profitability or a new fill.

At00:10 local the first live close yielded63 receipts and63 evaluated work items.
Hourly/4h contexts63/63. Source age<5s, WS connected/subscription acknowledged.
History bootstrap still has36 pending repairs; one public_history_TimeoutError
is retried by the unchanged60s backoff. DEGRADED is therefore truthful; no claim
of full readiness until bootstrap clears. No stale data fallback, no forced order.

## Exact changes

- New manifest research_lab/config/cpc_successor_coverage_membership_survivors63.json:
  parent original capacity64 seal; remove1000000BOBUSDT from symbols and retained,
  31 retained +32 added unchanged; explicit PUBLIC_MARKET_SETTLING provenance.
  Seal fc565dbcc5e3470327b80e7649b776cd151654f7b0691281d5dba7c00930c3b2.
- New resource profile and cpc_successor_coverage_resources_survivors63.json:
  only schema and exact symbol count differ from64. Same4network workers,
  16market pairs/min,2CPU/1GiB, bounded audit queue512/reserved128 and15s deadline.
- coverage_survivor63_contract.py pure validator; coverage_resources_v2.py,
  run_coverage_feed_v2.py and signal_plan_v2.py recognize only explicit63 variant.
  Public current eligibility check remains intact; no bypass of startup guard.
- execution_layer_v4/successor_demo_consumer_v2.py supports approved63 manifest;
  execution_layer_v4/ui/app.py presents bounded63/126side rows, strict seals retained.
- Entry App Compose replaces membership/resource command arguments and read-only
  mounts only; market capacity64 policy, image/security/resources/restart unchanged.
- Activation policy changes only membership_path/membership_sha256, with temporary
  orders_enabled=false during installation then exact original Demo authority restored.

No Collector/App trading/manager/other project restart. Exact consumer child refreshed;
UI gunicorn workers HUP. Source App was already stopped; update203 and start205.
Other owner start/restart/status/OOM snapshots and sealed unrelated files match.
Original64/32 artifacts preserved. No DB migration, ledger restore, cohort reset,
trade deletion, price/geometry regeneration or expiry extension.

## Verification

127 Linux regressions PASS, zero skips, including actual deployed UI snapshot;
126 were run before source startup with live acceptance explicitly deferred,
then all127 run after the new source appeared. Two Node renderer suites PASS.
Tests cover exact sole exclusion/no replacements, tamper/authority rejection,
unchanged resource budgets, actual63-worker evaluation and immutable15s publication,
V4 constructor/quote scope,63 UI rows, plus legacy32/64 and protection/read-recovery.
An old64-test MagicMock was updated for the already-existing read metrics/quote
status fields; no production behavior was changed to make the test pass.

Evidence:research_lab/reports/successor_survivors63_verified_20261006.json.
Backup:backups/successor_survivors63_20261005T210306Z, includes original Compose,
activation, old files, source outbox and all sealed hashes. Secrets-bearing Compose
backup is0600; never display it in UI/logs.

## Runbook and rollback

```bash
sudo python3 /mnt/SlotEng/Project/trading/tools/deploy_successor_survivors63.py status --backup /mnt/SlotEng/Project/trading/backups/successor_survivors63_20261005T210306Z
sudo python3 /mnt/SlotEng/Project/trading/tools/deploy_successor_survivors63.py verify --backup /mnt/SlotEng/Project/trading/backups/successor_survivors63_20261005T210306Z
```

Rollback requires pausing new entries under the existing V4 lock, stopping ONLY
trading-entry-v2 and then deploy_successor_survivors63.py rollback with exact backup.
It restores original changed code and App Compose, leaves entries paused, never
restores reservation DB/history. Refresh only the consumer child/UI afterward.
Do NOT automatically start original64 because BOB remains SETTLING; do not restore
old outbox as an executable queue or reenable until a valid scope is verified.

## What is still unchanged

Closed5m decision;1h/4h context; original close+15s expiry; quote age2s; spread20bp;
existing Public-Demo basis bound. Max10 positions, max100USDT notional per trade,
isolated5–20x, strategy-derived stop geometry, protection/recovery core unchanged.
No mainnet authority. Cold reboot not performed; unless-stopped configuration is
retained, but the previous automatic reboot behavior is not claimed re-tested.
