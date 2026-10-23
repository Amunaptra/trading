# V2 pilot — conditional current-market scheduling

Date: 2026-10-02 local / 2026-10-01 UTC. Host: TrueNAS192.168.100.197,
`/mnt/SlotEng/Project/trading`. App: `trading-entry-v2` ONLY.
Preparation/research, authorityNONE, ordersfalse. This is not an executable motor.

## Implemented map and ownership

| Stage | Owner / evidence | Current status |
|---|---|---|
| Public universe membership | Existing shared-Public cached universe | 12-symbol pilot independent of V1 gates |
| Public actual closed5m | Existing pilot WS / first receipt / closed flag | Running, bootstrap never fresh signal |
| Frozen closed1h/4h context | Bounded read-only shared SQLite | Context only; no confidence rejection |
| Long/Short breakout/retest | Existing entry_window_v2 | Same numeric bounds, structural3-bar stop |
| Admission to market read | New scheduler, qualifying pattern+geometry only | Running, original15s close deadline |
| Current BBO/depth | New RO transport, one Public20-level depthGET | Real independent BTC read proved |
| Account taker fee | Existing V4 credential owner + exact Demo GET allowlist | Real independent BTC read proved |
| VWAP/risk/cost/room/net-R | Existing pure entry_market_join_v2 |181 tests; natural joined window not yet observed |
| Evidence / status | Own cold hash-chain / bounded status namespace | Running, separated from V1 outcomes |
| Economic outcomes | Causal future observations with stop/target ordering | Not completed by this change |
| V4 Demo signal adapter | V4 remains sole lifecycle/order owner | NOT authorized/wired |

Stop, target and all original geometry/cost thresholds remain fixed. A worse
current price cannot move the target outward to manufacture2R. Pattern waits,
invalidations and missing-data states do not trigger new book/fee requests.
1h/4h regime confidence cannot veto the early pattern as in old V1 selection.
ALL_CONFIRMED_LEGACY barrier policy remains unchanged, NOT economically validated.

Public book + Demo fee measures contemporaneous Public cost; NOT executable Demo
depth, actual fill or realized profit. 100USDT diagnostic notional is not an
allocation, margin setting or order size. Both sides share one pair per coin/close.

## Bounds, hot/cold separation and failure behavior

- Same12 symbols/512MiB/1CPU/pids64/RO root/tmp32MiB/log5MiBx2. No new app added.
- WS/cache/context admission never waits on network book/commission calls.
  HTTP runs off-loop: max2 candidate tasks, each2 parallel read requests.
- Own cap6 read pairs/rolling minute,12 coalesced pending symbols, bounded12
  status results; unrelated V4 traffic is NOT reserved by this local budget.
- History's existing12/min serial bound remains separately unchanged. Source
  shared-pressure callback and observed weight headers retain backoff controls.
- Original source close TTL15s is checked before queue, before read and after
  both reads. No delayed stale candidate is relabeled fresh; no same-close retry.
- Each request timeout4s, response<=1MB, depth<=20 levels. Missing weight header
  unavailable; HTTP418/429 honors Retry-After, including longer second-host delay.
  Both futures complete before classification; partial attempt counts retained.
- Current observed-weight ceiling1680 is cached Public2400 x existing70%headroom,
  applied conservatively to both host headers. This is NOT an independently
  validated Demo rate-limit model. Crossing it defers FOLLOWING captures60s;
  no threshold is loosened to force entry. Budget-delayed candidates can expire.
- Narrow RO V4 code/settings/credential overlays replace the previous empty-only
  mask. Commission transport permits ONLY signed GET exact Demo commissionRate,
  exact symbol parameter; order/cancel/mainnet/wrong endpoints reject before I/O.
  No V4 state/runtime RW mount, no new CLI authentication/profile or secret output.
- Raw source, queue job and market result write only own daily cold audit.
  Runtime status never scans large history. Audit queue128/day64MiB remain
  explicit stop bounds; restart/cancel failures are not converted into successes.

Official request definitions: [Binance market data](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data)
and [account endpoints](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/account).
Depthlimit20 weighs2; signed commissionRate weighs20.6 pairs/min means own maximum
Publicweight12/min and Demoweight120/min; shared-IP usage may be much higher.

## Concrete verification (not economic validation)

- `python3 -m unittest discover -s research_lab/cpc_successor_v1/tests -t .`:
 181 local/live tests pass.15 focused tests pass inside actual restricted pilot:
 `python3 -m unittest research_lab.cpc_successor_v1.tests.test_entry_market_scheduler_v2`.
- Exact Demo allowlist/no-order tests, Long/Short accepted-current-join fixtures,
  immutable fixed geometry, stale before/after reads, duplicate close, resource
  cap, shared pressure/headroom, Retry-After/partial counts and off-loop HTTP.
  Fixture success is NEVER natural market or forward-outcome evidence.
- App update59985 SUCCESS, only pilot recreated at23:14:38UTC. Six protected
  Collector/shared-Public/V4/V1 starts + sealed entry/window/gateway hashes match.
- Actual23:15 and23:20UTC closes:24 receipts/both-side evaluations. Latest12/12,
  HEALTHY_SOURCE,158–3458ms receipt delay,0–5ms internal evaluation. Startup warmup
  kept explicitly.84.05MiB/512MiB, restart0/OOMfalse.288 cold rows hash-verified,
  77 current generation. No naturally admitted current-market job in this proof.
- Latest24 side states:12 volume-floor UNAVAILABLE,11 WAIT_BREAKOUT,1 INVALIDATED.
  This is limited coverage, not a claim that511-coin opportunities were absent.
- Separate BTC read probe actual23:19:49.021–23:19:54.039UTC:1 Public depthGET,
 1 Demo feeGET, READ_PAIR_VERIFIED,0writes. Observed Publicweight800/Demoweight2616;
  Demo value exceeds scheduler's conservative1680 ceiling. This is a shared-load
  observation, not HTTP429 and not a proven violation of a Demo account limit.
- The saved probe filename's stamp232100Z is an attempt label, not its clock;
  source receipt/start/completion timestamps inside the artifact are authoritative.
- Initial attempt231400Z failed report write because runtime parent is RO. Its
  HTTP result/counts were not saved and remain UNKNOWN. Fixed output to own RW
  subdirectory; retry separate. Windows short-path regression assertion normalized
  before final181 passing tests. Neither failure is hidden or pooled as an entry.

Saved proof:
`research_lab/reports/cpc_successor_entry_market_scheduler_v2_live_20261001T232400Z.json`.
Actual verification clock23:22:57UTC inside proof, not filename stamp.
Saved manual source probe:
`research_lab/runtime/entry_v2_pilot/cpc_successor_market_transport_probe_v2_btcusdt_20261001T232100Z.json`.

## Where to inspect

`research_lab/runtime/entry_v2_pilot/status.json`:
source health/context, per-coin pattern results, `market_admission`, and
`market_scheduler` -> counters/pending/inflight/backoff/latest side joins.
Market result top CURRENT_MARKET_EVALUATED means evaluated, NOT accepted;
inspect each side status/reason/geometry/cost. ENTRY_MARKET_WINDOW_OBSERVED still
has authorityNONE and eligiblefalse. Empty market results means no admitted window
yet, not a stopped socket. Manual probe counts are separate from natural scheduler.

Cold audit `data_lake/cpc_successor/entry_v2_pilot/date=YYYY-MM-DD/events.jsonl`:
MARKET_JOB_QUEUED freezes sources/structures/barriers/policy; MARKET_JOB_RESULT
retains actual reads or classified failure. Do not use this history as hot input.

## Changed files, backup and rollback

Worker run_entry_feed_v2.py; new entry_market_capture_v2.py,
entry_market_scheduler_v2.py, run_entry_market_transport_probe_v2.py; scheduler
policy/source pilot policy, app definition, two test files, verification/deploy
helpers and current docs. Pure entry/window/join, V1 threshold/card, Collector,
V4 manager/sync/gateway source and old ledgers were not modified.

Backup `.197:backups/entry_market_scheduler_v2_20261001T231205Z/` contains source
archive, new-files manifest, before/installed hashes, protected starts, sealed
dependencies and private app-config-before. Do not expose private mount inventory.
Rollback ordering, after confirming no concurrent edits:

1. `sudo midclt call app.stop trading-entry-v2` ONLY. No protected app restart.
2. Restore ONLY scoped pre-phase worker/pilot policy/app source from source-before
   archive and hashes, preserving newer edits/evidence. Do not restore the whole
   project. Existing old policy has market_reads_enabledfalse.
3. Apply app-config-before's `custom_compose_config` ONLY to trading-entry-v2;
   wait for app.update job success. Restoring old mounts before old source would
   leave enabled worker without its required fee owner, so follow this order.
4. Verify12-symbol closed-event coverage, disabled market requests, protected
   starts and sealed dependencies. Preserve new raw audit/probe/report evidence.

## Next phase, not completed

Natural closed5m-window/current-cost causality, validated level-role/remaining-room
policy and chronological expectancy/outcome ordering are still required. Do not
report transport success as profitable signals. Larger-universe feed sizing is
not proven by12-symbol pilot. V4 publication/reservation/executable Demo basis and
lifecycle integration remain a separate explicit authority decision, not implied
by continuous no-orders observations. No research success or capital claim made.
