# Liquidation Stabilization Forward Capture Deployment V1

Date: 2026-09-03  
Host: TrueNAS `/mnt/SENG/trading`  
Status: `ACTIVE_RESEARCH_ONLY`  
Runtime authority: `NONE`

## Delivered boundary

The passive sidecar collects only forward evidence. It cannot create a signal,
setup, plan, order, position or V4 state. The existing Collector UI and V4 code
were not modified.

Inputs:

- Binance USD-M public `!forceOrder@arr` WebSocket snapshot stream;
- Binance public 5-minute open-interest statistics for BTCUSDT and ETHUSDT.

The liquidation source is explicitly labeled
`LATEST_PER_SYMBOL_PER_1000MS_ONLY`; it is not represented as a complete
liquidation tape.

The live `fstream /market/ws/!forceOrder@arr` envelope is also treated
fail-closed. When Binance supplies `st`, only `st=1` is accepted. The observed
live envelope can omit both documented top-level `st` and `ps`; in that case a
record is eligible only when its order symbol belongs to the frozen configured
USD-M allowlist (`BTCUSDT`, `ETHUSDT`). The record persists which discriminator
path was used. Missing discriminators never authorize an arbitrary symbol.

## Durable outputs

- Liquidation snapshots:
  `data_lake/market_events/binance_usdm/force_order/date=YYYY-MM-DD/events.jsonl`
- WebSocket connection coverage:
  `data_lake/market_events/binance_usdm/force_order_coverage/date=YYYY-MM-DD/coverage.jsonl`
- OI observations:
  `data_lake/market_state/binance_usdm/open_interest_5m/date=YYYY-MM-DD/observations.jsonl`
- Bounded status snapshot:
  `research_lab/runtime/liquidation_stabilization_forward_status.json`

All shared source families use UTC-day partitions, canonical JSON,
append+fsync and independent SHA-256 predecessor chains. Strategies reference
these sources and never copy them. OI `(symbol, period_end_ms)` state is
restored from disk on restart so the latest API window is not duplicated.

Connection coverage has its own chain and records only intervals during which
the all-market force-order socket remained open. Gaps are preserved. A missing
event can be classified as zero only for an explicitly requested interval that
is completely covered.

## Failure handling and observability

- WebSocket reconnect uses exponential backoff capped at 30 seconds.
- OI requests have a 15-second timeout and run every 30 seconds while writing
  each new 5-minute observation only once.
- Status is atomically replaced every two seconds.
- WebSocket messages, non-target symbols, invalid target payloads and durable
  target records have separate counters; they are not collapsed into one
  ambiguous filtered count.
- Container health requires fresh status, an active WebSocket and fresh OI.
  Any invalid target payload makes the healthcheck fail until a controlled
  restart, so a connected socket cannot hide an incompatible target schema.
- Existing Telegram health monitoring now checks status age, WebSocket state,
  OI age, schema and immutable `runtime_authority=NONE`. Its existing
  three-failure debounce, deduplication, reminder and recovery policy remains
  unchanged.

## Verification evidence

- Local deterministic tests: `10/10` capture tests passed.
- TrueNAS image tests: `10/10` capture tests passed; combined capture,
  materializer, Feature Engine and MarketContext suite passed `30/30`.
- Telegram monitor direct tests: `6/6` passed locally and on TrueNAS.
- Real-network smoke: WebSocket connected; reconnects/errors zero; four OI
  observations written; healthcheck passed; 4/4 hash chain passed. Temporary
  container and smoke files were removed.
- Controlled persistent restart: rows before restart 4/4 unique; after restart
  5/5 unique, zero duplicates. The fifth row was a genuinely newer BTC period.
- Live proof after activation: container `healthy`; WebSocket connected;
  OI errors zero; OI chain 6 records; liquidation chain zero records because no
  qualifying BTC/ETH USD-M snapshot had arrived yet.
- Current storage footprint at proof time: 6 KiB.
- Collector and V4 remained healthy. All existing trading containers remained
  running.
- Durable connection-coverage proof: three chained connected intervals were
  verified immediately after activation; the latest two were 54,489 ms and
  60,015 ms, covered BTCUSDT/ETHUSDT and contained no gap between them.
- A first deployment attempt exposed a permission failure in the new coverage
  directory and an unsupervised background-task weakness. No false coverage
  record was created. Directory ownership was corrected and task supervision
  now terminates the service on any background failure; both were re-tested.

Implementation SHA-256:

- capture module:
  `8d4bf368245c7f4d8014c1130e9c20854446f94cf128208f9acd55e6421fb618`;
- TrueNAS Compose:
  `c7e2097ba7edb04581fcf8af2c0584799bc940268e4c20d5a10f8da552626808`;
- Telegram monitor:
  `23d882abf004942e6751bed567a51b72e1796138e036fa4ccddd5f49098623ff`;
- shared feature materializer:
  `543b0925345e2be197c7432656bd9d9770b5fbdc7c275bc5ab744077e58d14a4`.

## Shared-data ownership correction

After activation, the initial strategy-named raw-data directory was migrated
to the shared paths listed above. Only the sidecar was stopped. Ten chained OI
records were atomically renamed within the same dataset; after restart the
chain continued at 11 records with 11 unique `(symbol, period_end_ms)` keys and
zero duplicates. The old strategy-owned raw path is absent. See
`docs/arch/data/SharedMarketDataOwnershipV1.md`.

## Rollback

Stop and remove only the optional `liquidation-collector` Compose service,
then restore the prior Compose and Telegram-monitor files. Forward evidence is
not deleted during rollback; it remains an auditable, independent data lake.

Signature: `LIQUIDATION_STABILIZATION_FORWARD_CAPTURE_ACTIVE_RESEARCH_ONLY`

## 2026-09-05 live payload compatibility correction

The production Binance USD-M all-market `forceOrder` envelope was observed as
`e`, `E`, `o`; it did not carry the documented optional `st` or `ps` fields.
The former parser therefore accepted 75,822 socket messages but persisted zero
target events. The corrected parser remains fail closed: when `st` is present
it must equal `1`; when it is absent, the nested order symbol must be in the
configured BTCUSDT/ETHUSDT capture allowlist. Missing both discriminator and an
allowed symbol is invalid, while valid non-target symbols are counted and
ignored separately.

After the isolated sidecar restart, live evidence reached 9,409 messages, 328
durable target records, 9,081 non-target records, zero invalid records, zero
WebSocket errors and zero reconnects. The sidecar was `healthy` with restart
count zero; Collector and V4 health remained OK. Ten transient OI request
timeouts were retained as telemetry, while the last successful OI sample was
fresh and container health remained green.

Focused local and TrueNAS suites passed 34/34 after adding an exact equality
test for prepared versus direct price-state computation. Current capture module
SHA-256 is
`977268c50a00b622c4df747d879b2409445ce3a80f4b4588dba67e64ab06278a`.
Rollback material is preserved at
`/mnt/SENG/trading/_rollback/liquidation_parser_predeploy_20260905T162413`.

Signature: `LIQUIDATION_FORWARD_CAPTURE_PAYLOAD_COMPATIBILITY_PASS`
