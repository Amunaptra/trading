# Post-clock source failures: complete eight-owner price reconstruction

## Decision

Keep the user's single-leg perpetual scope. No live source, entry threshold,
exit, stop, size, leverage, or eligibility change is justified by this diagnostic.
All eight original source decisions reproduce their native predicates. Four
Demo stops also show a PUBLIC closed-price return inside their original frozen
range before Demo exit. Thus an explanation consisting ONLY of Demo execution
or stale entry quotes is insufficient for these four cases.

This does not establish an economically qualified replacement. The live source
detects a previous wallclock-hour range crossing / same-bar reclaim, not the
birth of an independently qualified profitable impulse. Correctly calculating
that pattern is not proof of follow-through or net positive expectancy.

## Population and immutable inputs

All eight owners from the final quote-repair epoch, not a stop-only selection.
Same frozen `capture_v1.json` SHA256
`0fae1969808df0c6528e84355f402bf2d646fe3a539cd55611f5f81892f92de3`.
Packet: `data_lake/research/successor_post_clock_epoch_20261017_v1/`.

New `original_sources_v1.json` SHA256
`bfc247a0f81c0ba939a4427684c8a62f7b70a3b7f8dc7aedfe165a7f44f18069`.
Each original event is matched to symbol, side, close, source-evidence ID,
policy/membership and exact original stop/target; record checksum and archived
24-bar price/receipt reconstruction are independently checked. Seven entries
are first closed crosses; the second CYS is a same-bar retest/reclaim.

New `public_paths_v1.json` SHA256
`6f765648620d808991be4e65950ce3754bc59e10a001c67cae3511c3d448f7ab`.
For each actual Demo holding interval, recover the next PUBLIC archive after
exit. It retains all pre-exit closed bars, with unchanged overlapping original
prices. Forward bars are outcomes ONLY, never decision features.

## Four actual stops

Returns below are PUBLIC Last close displacement from original PUBLIC signal
close divided by original source risk. They are NOT actual Demo realized R.
The last pre-exit PUBLIC close is used, not a post-exit candle extreme.

| Symbol / direction | Minutes after frozen hourly context | Source stop distance | Last pre-exit Public close R | Public closed back inside base |
|---|---:|---:|---:|---|
| AGT / long | 20 | 5.596% | -0.483 | Yes |
| METIS / short | 35 | 1.298% | -0.804 | Yes |
| first CYS / long | 45 | 0.930% | -0.636 | Yes |
| TIA / short | 5 | 1.478% | -0.719 | Yes |

AGT's retained 24-bar endpoints show +20.576%, but prefix start is NOT a unique
impulse origin. TIA is the first five-minute signal after its hourly context and
still fails: proximity to the hourly refresh is not movement freshness.

AGT/METIS/TIA actual Demo entry was favorable versus the original PUBLIC book
reference by approximately43.15/9.28/16.91bps; first CYS was adverse8.45bps.
These are cross-venue/reference comparisons, not a synchronized local POST
slippage audit or a claim that all entry execution is perfect. Along with the
already-reconciled original protective stops, they do not support calling these
four losses a common worse-entry or profit-lock bug.

No Public close crossed its original stop before these four Demo exits. The
exit-straddling bar's extremes occur at unknown times and are excluded. Thus
this does NOT prove that Public Mark would have stopped simultaneously, or that
Demo fills/trigger paths match Public. It proves adverse PUBLIC follow-through
and base reentry at observed pre-exit closed prices.

## Winning controls forbid the convenient patch

One of four positive Demo closes also reentered its original base: A, later
closed by profit-lock net+0.80891910. It even has a PUBLIC Last close beyond its
original stop while the actual Demo position later wins. Public Last is NOT Demo
Mark (the actual protection trigger basis); this is not proof of missed Demo SL.
Nor is Public Last a Public Mark executable-stop simulation.

Therefore neither "all loss is only Demo" nor "close every base reentry" is a
qualified cure. A's counterexample remains visible; DUSK's profitable close
keeps its original execution-incident exclusion. No losing/winning label is
changed to make the result look cleaner.

## Verification and operational boundary

10 local tests PASS: full eight-owner reproduction; source/owner/checksum/stop
drift; missing/duplicate forward owner; exact exit clocks; entry/exit-straddling
extrema exclusion; preserved winning and excluded controls. All10 NAS tests PASS;
complete parsed source/path result equality PASS. Fresh consumer ACTIVE_DEMO,
orders_enabled=true,302ms status age at proof; same epoch1792235805417 and
PID1099594 identity verified INSIDE the manager namespace. Financial pins unchanged.

Original locator first reported an unmatched A within a narrow search window;
adaptive positive seeks recovered it. Follow-up AVAAI likewise needed a larger
trailing batch window. These are I/O locators, not price gates. Positive byte
pointers/checkpoints avoid repeating recovered historical scans. Locator misses
never become proof of absence; global chain completeness is not asserted.
Final original-source scan117,301,233bytes; resumed forward scan133,588,811bytes.
Those counters exclude endpoint probes and earlier partial attempts, not total
disk I/O. Both use existing archives, zero new exchange requests and no Collector
change. No service restart or financial/runtime write.

`proof_v1.json` used host `/proc` for a container PID and cannot establish process
identity. Preserve it. `proof_v2.json` checks the manager's actual PID namespace;
financial hash guards run before/after analysis. This evidence-harness correction
is not a consumer outage or a trading repair.

Economic root remedy remains OPEN. Earlier full-cohort entry/age/body/exit/risk
studies remain applicable: do not fit another cutoff to these eight observations
or silently promote the previously unqualified price-owner planner.
