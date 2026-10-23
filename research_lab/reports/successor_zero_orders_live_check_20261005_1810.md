# Live zero-order diagnosis — 2026-10-05 18:10 local

Read-only check; no production code/config, risk, orders or service changes.
TrueNAS192.168.100.197 remains authoritative. Activation and live8094 coverage
API both confirm ACTIVE_DEMO/orders_enabled=true, consumer fresh/connected.
No active reservations. Source evaluates64 symbols in~3.18seconds after close;
no container restart/OOM. This proves transport activity, not successful trading.

Six attempts recorded since the Demo quote-path repair; all stopped BEFORE
entry reservation/submission. Exact per-candidate records are in
execution_layer_v4/runtime/successor_attempts_v2.sqlite3.

| Local completion | Symbol | Actual stopping reason |
|---|---|---|
| 16:15:14 | PHAUSDT | Fresh post-plan Demo quote unavailable after400ms wait |
| 17:10:11 | SANDUSDT | Demo spread above existing20bp limit |
| 17:15:10 | BRUSDT | Fresh post-plan Demo quote unavailable after400ms wait |
| 17:20:08 | BRUSDT | Demo spread above existing20bp limit |
| 17:25:08 | SANDUSDT | Demo spread above existing20bp limit |
| 17:35:10 | SANDUSDT | initial_account Demo REST ReadTimeout |

PHA preparation: prerequisites4272ms/account918ms/quote400ms; original expiry
16:15:14.999, attempt stopped16:15:14.212, only787ms left. BR17:15:
prerequisites3523/account963/quote400ms. Last SAND account timeout3348ms,
after1579ms prerequisites. Other successful WS reads were0ms, quote ages
1750/243/418ms. Previous REST-quote staleness fix did not fix ALL entry failures.
Do not claim "only awaiting a trade" or natural end-to-end acceptance passed.

UI discrepancy: renderCards unconditionally writes "gözlem aşamasında" in
the main subtitle. Old renderSuccessor contains "GÖZLEM — emir yok" but in
the CURRENT served8094 JS it has no call sites (one occurrence: definition).
Active polling calls renderCoverage and live API says Demo active. Exact URL/
cache state of the user's displayed old observation card was not inspected.
Do not interpret the source's NONE authority as the separate V4 Demo writer
being disabled, or change source authority to cure a UI label.

Additional READ-ONLY12second Demo WS sample (not the historical rejected quotes):
BR spread13.646bp, SAND1.453–2.905bp, PHA1.341–2.683bp. Timestamp pairs in
sample all fresh; BTC spread varied2.073–40.454bp. Therefore a symbol is not
permanently untradeable, and current spreads cannot replace historical prices.
The original rejection log retains reason/quote age, not exact bid/ask spread;
avoid fabricating those historical numeric spreads.

Current quote stream status45fresh/64 at initial snapshot, one reconnect,
91549 rejected events since process start; exact event rejection classes are
not instrumented. Sample does not reproduce historical missing-price failures.
Source context initially missing1000000BOBUSDT/BARDUSDT/BSBUSDT; next API
snapshot had62/64 contexts. That transient issue does not explain already
prepared BR/SAND/PHA plans failing in the independent Demo consumer.

Recommended next implementation (not implemented by this diagnosis): correct
UI labels using fresh V4 authority, show bounded per-candidate reasons; address
read-only preparation recovery and quote-wait/deadline budgeting with measured
freshness, ORIGINAL signal TTL and all protection/claim controls preserved.
Never blindly widen20bp spread cap or relabel old quotes as fresh to create orders.
