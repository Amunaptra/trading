# Event-driven range discovery: engineering evidence, not economic promotion

Status: IN PROGRESS. No production source, config, Collector or financial writes.

## What changed

Candidate source `tmp/successor_setup_geometry/event_range_v3.py` defines a
price-owned observed range rather than reseeding the latest twelve bars at an
hour boundary. Two distinct confirmed extrema establish its frozen boundaries.
Confirmation uses two closed bars on either side, with explicit strict-unique
extrema; tied plateaus do not overwrite the prior boundary. This tie policy is
different from legacy ties-allowed inventory and is a research definition,
not a parameter selected using winners and losers.

Formation, first closed cross, continuation and failed cross are separate
events. Returning inside after a cross invalidates that attempt. An old failed
range cannot resurrect; subsequent structure requires both pivot timestamps
after failure. A continuing movement may form a child range ONLY from two new
post-cross pivot events, with parent setup ID retained. A new hour, rolling
window, stop width or change in context cannot create a child setup.

Data flow: closed price bars -> five-bar pivot confirmation -> observed range
owner -> causal first-cross/continuation/failure evidence. Source receipts,
volume quality, economic qualification, signal planning and V4 remain separate.
No new execution layer or market requests have been added.

## Verification

11 local / same 11 Linux tests pass: both directions, hour-clock shifts,
future bars, duplicate/conflicting bars, gaps, five-bar bounded state, restart
after every bar, frozen identity, separate child structures and checkpoint
contracts. Replay discovery ignores historical outcomes, original hourly
decision and original stop/risk. Future bars cannot affect a past result.

Frozen original price prefixes: 97 complete / 3 UNKNOWN. At original entry:
26 first crosses, 11 old continuations, 22 inside observed range, 38 waiting
for separate structure after failure. Later prefixes: 15 complete; 5 first
crosses, 4 old continuations, 5 inside and 1 waiting after failure. Both report
JSON values equal Linux row-for-row. Final implementation hash is embedded.

These are selected historical candidate windows, not full-universe discovery.
Overlapping windows are not independent trades; warm-start endpoints affect
which prior price structure can be observed. Frozen price bars do not prove
first-known contemporaneous receipts. No alternative fills, fees, stops,
targets, position sizing, portfolio allocation or hypothetical PnL were run.

## Economic check that prevents premature promotion

Only AFTER discovery outputs were fixed, joined historical outcome labels for
a descriptive check. Original 26 first-cross-aligned entries: 10 stops,
11 profit locks, 5 targets; their actual historical net was +1.36027705 USDT.
Later 5 first-cross-aligned entries: 3 stops, 2 profit locks, zero targets;
actual historical net -6.34658350 USDT. These are NOT returns of this candidate
strategy: original engine stop/target/exit/size remained in those trades.

Thus a price-owned first-cross definition alone does NOT establish positive
expectancy. Do not promote it as a filter or say that discarding the remaining
records rescues losses. This confirms the unresolved economic part of the
root problem: an observed range crossing is not, by itself, qualified evidence
of continuation or of a reachable arithmetic 2R target.

## Next and rollback

Use price-owned event identity as the proposed source contract, while keeping
economic acceptance separate. Need independent range formation/continuation
evidence with measured volume and pre-entry volatility, authentic receipts,
cost/executable-price geometry and non-selected prospective outcomes. Existing
historical prefixes lack volume; do not fabricate it or fit more gates to this
cohort. Live volume retention already added separately supplies future source
evidence. Candidate is inert; rollback is no runtime adoption. No services
restarted and no winning live strategy behavior changed. Goal remains ACTIVE.

Artifacts: `successor_event_range_discovery_20261010_v3.json` and
`successor_event_range_discovery_holdout_20261010_v3.json`. v1/v2 retained but
superseded because they omitted child structure ownership and/or source hash.
