# Public closed-5m V2 limited pilot

2026-10-02 local / 2026-10-01 UTC. Host `.197:/mnt/SlotEng/Project/trading`.
The operator's next-step instruction follows the proposed isolated 12-symbol
transport test. Scope: source/pattern measurement, NOT whole-universe activation,
economic validation, V4 promotion or an order-producing motor.

## Running map and ownership

```text
Read-only cached Public universe (525 at installation)
  -> BTC/ETH + 10 deterministic lexical quantiles (NOT V1 shortlist)
  -> one Public WS subscription, actual closed 5m receipts
  -> 24 scalar bars per coin; newest-close admission; 15s freshness
  -> exact frozen closed-1h/4h context, warmed off the WS hot path
  -> Long AND Short current breakout/retest/geometry, unchanged V2 policy
  -> bounded status + daily cold hash-chain evidence
  -> STOP: no recurring depth/fees, no market join, no V4 orders
```

The separate TrueNAS Custom App is `trading-entry-v2`, container
`ix-trading-entry-v2-feed-1`. Existing `trading` and `trading-successor` apps
are not updated. Collector, V4, their start times and sealed entry thresholds
are protected. Selection is a coverage/resource sample, not a trading universe
decision or a maximum-position limit. Pilot symbols:

`0GUSDT, ARPAUSDT, BRUSDT, BTCUSDT, DOODUSDT, ETHUSDT, GRIFFAINUSDT,
KMNOUSDT, NEARUSDT, PYTHUSDT, SPORTFUNUSDT, USTCUSDT`.

`entry_context_v2.py` extracts the identical read-only context routine from the
manual probe. The manual probe still imports it as `_context`; its book/fee
behavior is unchanged. No V1 score/regime-confidence gate is used by the pilot.
Context requires 1600 canonical closed 1h observations; missing data is explicit,
not fabricated or substituted from Demo. Current policy/thresholds remain sealed.

## Budgets, evidence and failure behavior

- Docker: 512 MiB, one CPU, 64 processes, read-only root, 32 MiB temporary area,
  bounded 5 MiB x2 logs, only three process-failure restarts. Ordinary transport
  outages reconnect internally with 1–60s backoff. No other app is restarted.
- One serial Public REST history repair, limit25: no more than 12 request starts
  per rolling minute, spaced at least 5.1s. Bootstrap is history, never a fresh
  signal. Pause when the existing source is stale/backed off/repairing; honor
  418/429 Retry-After and observed IP-weight headroom. This is an observed IP
  budget, NOT exclusive reservation against other processes on the same IP.
- The original shared Public service owns its SQLite cache/status. Pilot reads
  them only. Runtime directory is mounted read-only, own subdirectory read-write;
  this sees atomic status replacement instead of pinning an old file inode.
- No private credentials, fee/depth clients or order clients in the worker.
  Execution directory is masked with an empty read-only mount. Verify mounts
  and environment names as well as the zero-write source counters.
- Own hot snapshot: `research_lab/runtime/entry_v2_pilot/status.json` every5s,
  at most12 latest results. Cold evidence:
  `data_lake/cpc_successor/entry_v2_pilot/date=YYYY-MM-DD/events.jsonl`.
  History JSONL is never read for hot decisions. Frozen barrier inventories are
  compressed with hashes for replay. Audit queue128, daily file64 MiB hard cap;
  full queue/budget causes an explicit pilot-only stop rather than silent loss.
- `HEALTHY_SOURCE` means actual current closed-event coverage, seeded history,
  matching context and confirmed connection for all12. `WARMING`/`DEGRADED`
  show missing symbols and reasons. Forming candles/REST history cannot count
  as live closed events. Docker health only proves snapshot progress, not source
  coverage, a tradable signal or profitability. The wrapped admission status
  marks transport installed and the core pure/no-IO. The standalone core itself
  still has no transport. Sparse forming updates are informational when the
  current actual closed event is confirmed; missing closes still degrade health.
- Source conflict/gap is quarantined and repaired; TTL is never renewed by a
  replay. Missing context produces WAIT_CONTEXT, not old-hour fallback. A given
  close is not retried later merely to manufacture a newer entry clock.

Official protocol references: [market WS](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/ws-streams/market),
[REST market data](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data).

## Verification / rollback

Actual verification at22:41:44UTC: the22:39:59.999 close was observed for all12
symbols and both sides evaluated. Arrival delay348–3247ms; receipt-to-evaluation
0–3ms. No backlog/conflict or missing context. Docker healthy, restart0/OOMfalse,
79.15MiB/512MiB. Twelve bootstrap GETs, maximum11 in any observed rolling minute.
All52 cold rows hash-chain verified (501246bytes). First WS open timed out once;
internal reconnect recovered, no process restart at that observation. That
artifact's source snapshot was DEGRADED only for sparse forming updates, although
all current closed events were confirmed. A later minimal status-only correction
keeps forming age informational while current-close/connection checks remain
mandatory; only the new pilot was restarted to load it. No strategy gates changed.
No ENTRY_WINDOW_OBSERVED in this first close:6 coins on each side fail the
unchanged quote-volume floor; Long3 INVALIDATED/3 WAIT_BREAKOUT; Short5
WAIT_BREAKOUT/1 WAIT_RETEST. Those are existing policy results, not transport
loss or fabricated accepted trades. This run proves feed wiring, NOT economics.

Proof: `research_lab/reports/cpc_successor_entry_feed_pilot_v2_live_20261001T224000Z.json`.
After status correction/restart, the22:49:59.999UTC close also arrived for12/12
symbols; current status HEALTHY_SOURCE, pending0/conflicts0/context errors0.
Latest process used77.57MiB/512MiB, restart0/OOMfalse, one connection attempt,
no new disconnect. Across both process generations:24 actual receipts,24
both-side work evaluations (48 side results),103 hash-verified audit rows,
24 history GETs/max12 per rolling minute. Arrival265–3447ms, hot evaluation0–4ms.
No whole-universe/fill/economic inference. Manual pilot restart and warming gap
are preserved, not presented as continuous coverage through the restart.
Final proof with deployed source hashes:
`research_lab/reports/cpc_successor_entry_feed_pilot_v2_live_20261001T225000Z.json`.
Protected starts and sealed dependency hashes unchanged; no private environment
keys and execution directory is empty/read-only. Shared source continues to own
its capture/status. No separate fee/depth/order requests were sent by this pilot.

165 tests passed locally and on `.197` before activation;166 after the additional
sparse-forming/current-close health regression. Test coverage includes
policy authority/capability ceilings, source-only hot path, gap/conflict/TTL,
unknown rate budget, 429, missing weight header, audit overload and reconnect.
Actual close/resource proof is recorded separately; tests alone are not feed
capacity, fill or economic evidence. No full-universe expansion is authorized.

Backup: `backups/entry_feed_pilot_v2_20261001T223621Z/`: scoped original files,
original-document hashes, new-file manifest, unchanged dependency hashes and
protected start times. Deploy helper: `tools/deploy_entry_feed_pilot_v2_20261002.py`.
TrueNAS create job59906 succeeded. Only the new app is created, not app.update.

Rollback first stops ONLY this pilot:

```bash
sudo midclt call app.stop trading-entry-v2
```

Preserve its cold audit/status. The extracted helper/probe can be restored from
the scoped backup after later-edit checks; no existing app config needs rollback.
Do not delete cache, Collector data, prior probes or historical ledgers.

Next unfinished: measured repeated-close coverage/load, bounded current-market
join scheduling; explicit barrier-role/economic validation; separate V4 adapter
authorization. Continuous 12-symbol source capture is not a finished tradable
V2 engine and does not prove the entire 525-symbol universe fits this budget.
