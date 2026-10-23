# Native price-layer longitudinal diagnostic — 2026-10-10

## Result and decision

All 10 declared symbols completed, with no archive/clock/geometry errors.
240 monthly archives (5m + 1h, February 2025–January 2026) were validated.
1,600 closed hours are warm-up: measured decisions start in April 2025,
not February. Both sides and all subsequent months remain included.

7,884 eligible window observations reduce to 6,401 earliest eligible
observations per symbol/side/hourly frozen context. These are NOT 6,401
independent trades: adjacent hourly contexts can overlap the same movement.
No coin/month/outcome filtering or threshold fitting was performed.

At 24 hours, combined breakout and retest first-observation paths:

| Side | Target first (2R) | Stop first (1R) | Unresolved/ambiguous | Target share among resolved |
|---|---:|---:|---:|---:|
| Long | 1,040 | 2,340 | 28 | 30.77% |
| Short | 937 | 2,045 | 11 | 31.42% |

At 120 minutes the corresponding target/stop counts are long 806/2,007
and short 741/1,809. No-touch, right-censored, and same-bar both-touch are
not silently classified as losses. The ideal resolved-touch sums at 24h
are -260R long and -171R short; these are NOT portfolio PnL or actual trade
returns and omit unresolved paths. A fixed 2R/1R resolved-path breakeven
fraction is 33.33% before costs.

Monthly variability is substantial: long June 38.52% versus November
22.50%; short September 22.71% versus November 37.14%. Do not choose these
months retrospectively as a tradable regime gate. These percentages combine
routes and only resolved observations; April is partial after warm-up.

The unchanged native price mechanism does not demonstrate a standalone
2R price-path advantage in this older liquid-coin universe. This weakens
the explanation that only recent small-coin/demo execution conditions caused
the problem. It does NOT prove the full contemporary signal/cost/profit-lock
strategy has exactly this expectancy, nor explain each actual stopped trade.

## Scope and source fidelity

Actual build_entry_window was used unchanged (12 base bars, 3 stop bars,
2R target, extension and room policy). Native 720-hour confirmed-pivot
price/confirmation projections match actual inventory at 6 samples per coin
(60 total) and synthetic tie/expiry/future tests. This projection does not
reconstruct full barrier role/breach/touch provenance. Minimal hourly
structure metadata is not authenticated contemporaneous feature evidence;
regime and momentum are explicitly not reconstructed. Closed-bar price
clocks are not receipt clocks. 1h OHLC matches every 12 constituent 5m bars.

No book, execution costs, fills, funding, profit-lock, position capacity,
counterfactual deployment, or current micro-cap universe is reconstructed.
No inference of financial success, exchange request, or financial write.

## Verification

- Historical reader/path/projection tests: 4 local + same 4 Linux pass.
- Summary integrity/earliest-clock tests: 3 local + same 3 Linux pass.
- Full downloaded 10-symbol results rehashed locally; regenerated summary
  equals the Linux summary as a complete object, including all groups/proofs.
- Summary SHA256: ba94d9802b975627dfa502c0720f569814d05159e82a6ff007a937065359b148.
- Contract and native source/policy hashes remain in the manifest; pinned
  native source hashes were checked before and after the historical run.
- One summary write failed with PermissionError on the root-owned research
  directory; retried with sudo, without overwriting any result or runtime file.

## Next root-cause work, not a gate patch

Inspect the causal origin of the frozen hourly 12-bar range: distinguish a
formed preparation structure from an arbitrary slice of an existing move.
The previous compression/volume cohort and delayed-confirmation proposals
did not justify promotion; do not recycle them under new names. Separate
setup formation, first tradable trigger, and structural invalidation before
changing entry timing or stop geometry. Any replacement needs a declared
causal mechanism and forward evidence; all historical months above are now
diagnostic, not untouched validation data.

Goal remains ACTIVE. No live entry/exit policy, Collector, V4 authority,
orders, ledger, service, NAS project or network changes in this work.
