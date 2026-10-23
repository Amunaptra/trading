# REST quote clock: implementation defect repaired, economic remedy still open

## Proven defect

The Demo WebSocket path validates exchange event/transaction timestamps. The
REST recovery path used HTTP read_started_at_ms as observed_at_ms and discarded
the response's transaction time. Therefore a newly fetched response could label
an old book as fresh or post-plan. A slow request could also label a genuinely
newer book older than it was. Transport age and book age were conflated.

The official Symbol Order Book Ticker contract exposes `time` as transaction
time. [Binance REST market-data contract](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data#symbol-order-book-ticker).
Two unsigned Demo samples (BTC/ZIL) also contained that field. Both samples were
fresh; they are not examples of old quotes causing a historical loss.

Before patching, six new test methods reproduced eight failing assertions/subcases:
old/missing/boolean/future exchange times were ignored; a post-plan HTTP read
could pass a pre-plan book; the existing custom age limit was applied to HTTP
time, not exchange time; timestamp provenance was lost.

## Repair at the owning layer

One shared `exchange_quote_clock` now serves WebSocket and REST, retaining the
existing maximum 2000ms age semantics. REST observed_at_ms comes from the
exchange transaction time, with received_at_ms and read_started_at_ms preserved
separately. Missing/invalid exchange time cannot be replaced by HTTP time.
Both direct REST and WS-recovery retrieval respect the caller's existing quote
age, post-plan boundary and original deadline. No TTL, spread, basis, quantity,
leverage, side, price-chase, source, stop or target threshold was changed.

This is not an extra trading gate or a new telemetry service. It corrects the
meaning of an existing freshness measurement at its source. WebSocket ordering,
reconnect, bounded subscriptions and ordinary fresh-quote behavior are retained.

## Relationship to the six investigated stops

All14 original attempt records were found by indexed candidate lookup. Twelve
used DEMO_WEBSOCKET; two used DEMO_REST_FRESH_RECOVERY: ONDO and ZIL, both stops.
Their original REST transaction times were not retained. Exposure to the flawed
path is established, but stale-book causation for either loss is NOT established.
The other four stops used WS. This fix therefore cannot be presented as a cure
for all six stops, all561 closures, or the source's negative net expectancy.

The separate IOC/funding investigations remain distinct. No MARKET-entry
promotion, historical PnL rewrite or profitable replacement strategy is claimed.

## Deployment and live proof

Host .197; source root /mnt/SlotEng/Project/trading. Backup:
backups/successor_rest_quote_clock_20261017T102942Z.
Correct lock/process namespace is ix-trading-v4-manager-1, NOT v4-sync.
An initial read-only preflight in sync had no consumer PID; the manager container
was identified from actual process inventories before any process operation.

Before install, the same manager-container V4 shared write lock was held, live
preimage/config hashes checked, signed Demo position/openAlgo/openOrder reads
proved flat, and read-only ledger inventory proved no active reservation.
No activation flag was changed. Only the exact singleton consumer child was
renewed (container PID523666 ->1093288); no App/container/manager/Collector restart.

Changed runtime code:

- execution_layer_v4/successor_demo_gateway_v2.py
  9f1eaeddeb26bdb08e13c1fd713ca2a71a2827d5d736e7a4e4d7b2f3157acde1 ->
  1f89fb0e9abeaf9c4e637aff641773298da4c6e22ecd5d21e50f5bc975682c40
- execution_layer_v4/src/successor_demo_quotes_v2.py
  3c01262cb424b6a50b6729703cc069988879c1a28be88992d3897a98ceda6b23 ->
  71ccb321f49ef04fbac87a8f2a1938c685b00ecdf0555c60e581fc840d593cd9

Three test files were installed, including nine new REST-clock tests. The old
Linux batch-pause fixture initially failed because it supplied only two mocked
policy reads while current code also reads policy for status publication. The
fixture now supplies orders_enabled=False indefinitely after the first active
read; no consumer policy logic was changed. The first failed NAS run is not
counted as validation.

Final staging AND installed-code runs:65/65Linux tests PASS, zero skipped.
Windows:64PASS/1DuckDB-dependent skip. Commands retain quote streaming/recovery,
batch safety and dispatch/protection regression coverage; no test opens a real
order. Installed source hashes match the tested staged source exactly.

Live verification at1792233046985:
new consumer started1792232983036; status age1613ms; ACTIVE_DEMO/orders_enabled=true;
one exact consumer PID1093288; no active reservations at that observation.
16/16Demo quote connections acknowledged;324/456quote symbols fresh at that
instant. Connected does NOT mean all quotes fresh: stale WS event rejection
remains visible and this report does not claim full quote-latency health.

One actual unsigned REST read through the INSTALLED gateway returned:

- exchange transaction/observed:1792233046363
- HTTP read started:1792233046060
- response received:1792233046985

Thus the installed gateway demonstrably uses the exchange clock, not the HTTP
request clock. Real data accepted is distinct from mocked stale-data rejection.
No forced entry was used to prove this fix. Economic forward results remain open.

Unchanged hashes:

- native entry source:c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224
- settings:a5e4ec6ba92718bd3bf5ebc228271b4e56cf84315c8a61c202c0fed526fa8690
- activation:450011f3625b405666493d70158386d1894ec70c13d4f92cb14b585f5052ed1a

## Artifacts and request accounting

Cold pack data_lake/research/successor_rest_quote_clock_20261017_v1 contains
probe.json and live_verification.json. Probe retains all14attempt transport
observations and the2unsigned response bodies; live proof retains complete
connection status, normalized quote clocks and unchanged financial hashes.

There was one failed local binance-cli invocation reporting 'after3retries';
its internal HTTP count is not known. It was not retried in a CLI loop. Fallback
NAS diagnostics made2explicit unsigned GETs; initial preflight2signed GETs;
flat install preflight3signed GETs; installed gateway proof1unsigned GET.
No exchange writes, extra continuous feed or mainnet request. API failure did
not cause disabling any safety check or inventing a historical timestamp.

Reproduction tools retained in the cold pack's code/ directory:
probe_successor_rest_quote_clock_20261017.py,
preflight_successor_rest_quote_clock_20261017.py,
run_successor_rest_quote_clock_stage_tests.py,
deploy_successor_rest_quote_clock_20261017.py,
verify_successor_rest_quote_clock_live_20261017.py.

## Rollback and remaining goal

Backup before.json pins every original/staged file and unchanged financial
policy. A rollback must use the SAME manager-container shared V4 write lock,
fresh exchange/ledger flatness and exact consumer identity. Restore original
gateway before its quote provider, atomically from that backup; refresh only
the exact consumer and verify policy hashes/status. Do not restore any ledger,
erase PnL or restart the App. Returning to the old code also returns this known
REST-clock defect; rollback is operational recovery, not an economic remedy.

The measured software defect is repaired and live-verified. The overall goal
of establishing and correcting the source of the stop-loss series is NOT
complete: neither all-loss causation nor a profitable source replacement has
been demonstrated. No new rejection cutoff should be fitted to these14 outcomes.
