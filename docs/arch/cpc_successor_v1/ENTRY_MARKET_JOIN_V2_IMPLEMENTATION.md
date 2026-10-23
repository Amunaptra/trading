# V2 Public closed-5m and current-market join

Date: 2026-10-02 local / 2026-10-01 UTC. Authority: `.197:/mnt/SlotEng/Project/trading`.
Mode: manually invoked, one-symbol/one-close preparation test. Not an automatic
universe admission service, economic validation or V4 execution promotion.

## Ownership and implemented chain

| Stage | Source / current implementation |
|---|---|
| Closed 1h/complete 4h context | Existing read-only shared Public SQLite, bounded 1600 bars |
| Frozen 12-bar base and intervening closes | One Public REST GET, at most 25 rows; actual NOW receipt |
| Current closed 5m | One Public `/market/stream` socket; closed event with exchange/receipt clocks |
| Pattern and structural geometry | Existing V2 prototype, both Long and Short; original bounds retained |
| Current BBO/depth | Existing `_public_depth`, one 20-level read |
| Account taker rate | Existing Demo gateway `capture_execution_commission`, read only |
| Entry/cost join | New pure `entry_market_join_v2.py`; no executor or ledger admission |

Historical REST bootstrap cannot invent a historical receipt at candle close.
Socket opens before bootstrap; duplicate/conflicting bars use the existing
receipt contract. Missing latest closed candle or stale close cannot be made
fresh by re-reading. The final current close is received from the live socket.
Full source receipts, raw market observations and causal context are retained
in the dated probe, not in the V1 forward ledger or live UI input.

The join first walks the visible book for actual candidate entry VWAP. It then
recomputes risk-to-stop, remaining room, fixed-target reward and book/fee cost
in R. Stop and target prices stay fixed: a worse price cannot move the target
outward to manufacture a 2R trade. Lost breakout, price beyond fixed geometry,
insufficient room/net reward or excessive cost are explicit non-entry results.

Cost uses a **Public book with Demo account fees**; this is a contemporaneous
Public cost estimate, NOT Demo executable depth, a fill or realized PnL. Any
later V4 adapter still needs its existing Demo compatibility/basis checks.
`ENTRY_MARKET_WINDOW_OBSERVED` remains authority NONE and non-executable.

## Resource and failure contract

- One symbol, both sides share the same source/book/commission reads.
- One close, at most 330s waiting, 1600 frames, 64KiB/frame, queue 16.
- No initial market frames for 10s fails explicitly. After valid updates, a
  sparse intrabar interval is counted, not confused with a missing closed bar;
  the close-age/overall deadline still rejects stale evidence. No hidden route
  fallback or automatic retry. Explicit SUBSCRIBE ACK is required.
- Caller declares close-delay budget (15s in this diagnostic, NOT a promoted
  strategy parameter). Book age 5s and fee age 60s reuse existing contracts.
- 100 USDT is diagnostic notional, NOT an account allocation or order size.
- Own lock and new dated runtime file; no existing report overwrite, main
  writer lock, forward outcome write, service schedule or Collector change.
- No new CLI authentication/profile: remote CLI is absent, so existing Demo
  gateway remains the credential owner. No secret logging or profile migration.

REST tuple fields/source were checked against official [Binance market-data
documentation](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data#kline-candlestick-data).
The `/market` WS route matches the existing live shared-Public implementation.

## Verification and evidence

135 local functional tests pass, including injected full-boundary Long/Short
flow, no-order-call assertion, stale/wrong-environment/gap checks, fixed target
under price chase, high fees, immutable inputs and sanitized network errors.
Live source evidence and final deployed test result are recorded in the
current handoff/changelog after the bounded probe completes.

Successful live proof: `research_lab/reports/cpc_successor_entry_market_probe_v2_stxusdt_20261001T210130Z.json`.
21:04:59.999 UTC closed candle, event +551ms, received +702ms; all market/fee
reads completed +7588ms. Explicit subscription ACK; 221 WS frames.
The captured book was 443ms old at completion; the Demo fee was 1ms old.
Exactly one Public bootstrap GET, one Public depth GET and one Demo commission read;
zero exchange writes. Both sides WAIT_BREAKOUT: there was no natural pattern,
so no fabricated stop/cost-in-R geometry or accepted entry. The real source/book
capture passed; full geometry/cost join is functionally verified by tests, not
yet demonstrated on a naturally observed live entry window. Public book / Demo
fee evidence does not prove a Demo fill or a profitable trade.

Initial failed attempts are preserved, never pooled as wins/losses:

- `cpc_successor_entry_market_probe_v2_stxusdt_20261001T204310Z.json`: legacy
  `/ws` address accepted connection but delivered zero frames; timeout.
- `cpc_successor_entry_market_probe_v2_stxusdt_20261001T204910Z.json`: Public
  REST bootstrap URLError; no fee or depth read reached. Precise cause was not
  retained by that version; do not retroactively label it DNS or rate-limit.
- `cpc_successor_entry_market_probe_v2_stxusdt_20261001T205200Z.json`: 40
  forming-candle updates, then a 10s silence. That diagnostic was too strict
  after valid data; do not claim the route delivered zero frames.
- `cpc_successor_entry_market_probe_v2_stxusdt_20261001T205950Z.json`: startup
  crossed the new hour before its required canonical context was available;
  stopped before any exchange request. Later read-only check confirmed readiness.

The old route was corrected to `/market/stream`, combined-stream identity is
validated, no-frame detection and classified Public-bootstrap errors added.
Later proof has a distinct output identity; all failed evidence remains.
The exact 12th post-context bar accepts real receipt delay rather than treating
milliseconds after its close as an extra bar. The 13th bar is still rejected;
the receipt validator independently enforces close-age. No numeric bound changed.

## Deployment and rollback

New files: entry_market_join_v2.py, public_5m_feed_v2.py,
run_entry_market_probe_v2.py and their three focused test files. No V1 source,
policy seal/threshold, Collector or V4 file was changed. Existing inert V2 entry
module/test changed only to correct the closed-bar versus receipt-age boundary.

Backup: `backups/successor_entry_market_source_v2_20261001T204303Z/`;
new-files manifest, dependency hashes, protected container starts, and scoped
source-before-route-fix/source-before-network-diagnostic archives. Final-source
and document backup supplement this same directory. No service restart.
Rollback disables manual invocation, restores only the scoped V2 source or
removes only exact manifest-listed new inert files; preserve all reports.

## What is not completed

There is no continuously scheduled V2 admission worker or automatic signal
publication. A manual source proof does not establish all-universe freshness
or strategy expectancy. Next is bounded event-driven admission/scheduling and
the explicit hard-barrier versus revisited-context policy decision. Do not
inherit the strict V1 hourly gate as an early-5m entry gate, or promote the
unbroken-only hypothesis from one retrospectively selected move.
