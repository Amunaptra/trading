# Successor full-scope Demo quote stability

Scope: the existing V4 Demo price reader. Strategy, 522 Public universe, 456 Demo quote symbols, source deadlines, fees/spread/risk settings, SL/TP and evaluation cohort stay unchanged.

## Verified root cause

Read-only probes on the actual .197 manager image compared the same Demo public WS endpoint. One456-symbol socket acknowledged all8 subscription batches but received23,382 events,22,003 already stale. Event lag reached26,888ms. It closed after41.32s: `sent 1011 (internal error) keepalive ping timeout; no close frame received`. The concurrent60-symbol socket remained open55.073s,10,044 of10,150 events fresh, typical low latency. This identifies full single-socket throughput/heartbeat failure, not server clock drift or an order API timeout. It does not identify Binance's internal infrastructure defect.

## Implementation

`DemoQuotes` retains every symbol but partitions FULL scope into groups of at most30 symbols:16 sockets for456. One async IO thread services all groups, avoiding a separate receiver/keepalive/consumer thread family per socket. Legacy scopes <=64 retain the existing synchronous route. Per-symbol lookup delegates only to its group's generation; a broken group cannot clear another group's quotes. Every actual disconnect clears that group's cache; accepted exchange timestamps are never refreshed or widened. Quiet synchronous sockets no longer reconnect solely because no book event arrived in30s; ping/pong still detects actual loss. Existing2s freshness and15s plan expiry remain unchanged. REST recovery remains explicit.

New bounded telemetry shows connected/total groups, group errors/details, last accepted/received timestamps and freshness. `connected` means all groups connected, not guaranteed fresh prices for inactive books.

Changed runtime file: `execution_layer_v4/src/successor_demo_quotes_v2.py`. Regression tests: `execution_layer_v4/tests/test_successor_demo_quotes_v2.py`.

## Verification and deployment

Isolated async full-scope observation:50s,8/8 sockets,zero reconnects,152–416 currently fresh symbols after initial5s. Stale messages are still rejected; all456 are not falsely labelled fresh.

The first8-socket revision is NOT final stability acceptance: its5minute observation showed stale backlog in60-symbol groups and one reconnect. In a separate loaded comparison,60symbols without compression accumulated19.466s lag,30symbols without compression rejected1,074 of6,164 events, while30symbols WITH compression kept all6,183 events fresh (max1,421ms). The final16-socket revision retains compression and30symbol cap; first live samples had371–455 fresh symbols, zero reconnects,16/16 connections.

Initial backup: `backups/successor_quote_shards_20261006T105755Z`. Final30-symbol revision backup: `backups/successor_quote_shards_20261006T110527Z` (its preimage is the intermediate8-socket code; use initial backup for original single-socket code). Only exact consumer children were refreshed; NAS, manager container, source, Collector and other projects were not restarted. Authenticated account was flat before changes and before enabling.120 actual-image Linux tests passed without skips for EACH revision. Natural activation restored exactly, with no policy changes. Longer live observation and controlled post-change E2E are separate acceptance items; do not infer strategy profitability.

## Rollback

Use the persisted `tools/deploy_successor_quote_shards.py rollback --backup /srv/ai-server/trading/backups/successor_quote_shards_20261006T110527Z` inside the manager ONLY after pausing under the shared V4 lock. It checks activation/hash drift and no active reservations, restores only quote code/tests and refreshes the exact child; it deliberately leaves entries paused. Never restore ledger/database snapshots or rollback other services. This returns to the intermediate8socket revision. Full original rollback must use the initial backup after a fresh explicit current-hash check, not blindly bypass the helper's drift check.

## Open exit-quality work

FIL natural TP was already on the exchange17min before activation. Its mark-triggered MARKET buy filled1ms after trigger at1.1840; simultaneous Demo seller-taker trades were1.1695. This is two-sided Demo execution divergence, not delayed V4 TP dispatch. A limit TP may bound price, but before activation it requires actual exchange capability checks and tests for persistent non-fill, partial fills, stop races, restart/ownership and cleanup. Stop MARKET protection must not be weakened. Existing TP behavior remains unchanged pending those proofs.
