# Price-owned planner comparison — 2026-10-14

## Decision

Do not promote this research policy as the stop-loss cure. Continuous price
ownership fixes the hour-reset identity defect, but an owner is not automatically
the correct financial stop. The proposed origin-stop policy rejects a known
winner and still proposes an original loser. No threshold or symbol exception
was adjusted to hide this result. The root-remedy objective remains OPEN.

## Implemented, not deployed

`price_owned_entry_planner_v3.py` consumes the existing persistent hierarchy and
indexed reference store. Birth, physical close-cross and single-bar rejection
are separately evidenced. An existing retest does not require a new birth or
an invented peak recross. Context refresh cannot manufacture a new source clock
or proposal identity; original close +15 seconds remains unchanged. Warm-up or
repeated cached bars cannot become forward entry events (new durable marker).
All output has NONE authority; book, fees and liquidity are NOT joined.

Explicit research policy: owner-origin stop, gross2R target, known-reference
minimum2.25R. These constants are not economically qualified. The old 3-bar
stop is NOT preserved. Holding the numerical cutoff constant while changing
its risk denominator is a materially different financial policy.

Target reference scope is frozen observed1h ranges and confirmed1h context
pivots. Local5m turns remain descriptive trigger/invalidation evidence, not
an additional automatic target-path veto. Earlier local-v1 retained that extra
veto; local-v2 removes it and declares the scope. This is a specification-role
correction after inspecting results, NOT an out-of-sample improvement or alpha.
Both artifacts remain retained; no old output was overwritten.

## Same original close, different financial geometry

34 pinned original decisions; five selected actual sources, all long. Original
source SHA `8cd177ccc4c9107b73a432a53fd8b3004d0d5655389fe1b8cec991e9b385e6bc`.

| Original trade | Original result | New geometry | Stop-distance multiplier | Original pivot R → same pivot, owner-stop R |
| --- | --- | --- | ---: | ---: |
| NIL13:10 | Profit lock | Wait geometry | 1.281 | 2.337 → 1.825 |
| RVN13:10 | Stop | Wait geometry | 2.250 | 2.875 → 1.278 |
| MOVR13:25 | Stop | Geometry proposal | 1.468 | 4.991 → 3.399 |
| STX15:10 | Profit lock | Geometry proposal | 2.392 | 5.549 → 2.320 |
| MOVR15:25 | Stop | Wait geometry | 1.368 | 2.784 → 2.035 |

NIL's nearest reference is unchanged(.07432), but stop changes.07135→.0711,
risk.00089→.00114, and proposed target.07402→.07452. Its rejection is explained
arithmetically by stop widening, not a newly discovered overhead reference.

RVN and second MOVR additionally retain previously discarded hour-range
references. On ORIGINAL risk those are only.0625R/.22105R ahead; on widened
owner-risk they are.02778R/.16154R. This proves the broad old room assertion
omitted known references; it does NOT establish those prices caused stops.

STX still proposes but its stop distance is2.392x the original. Keeping that
row cannot be credited with the original winner's PnL: entry management, stop,
target and risk-normalized payoff differ. MOVR13:25 still proposing likewise
does not prove the new trade would stop; its new outcome was NOT simulated.

## Limits and evidence

The trace carries only the originally selected context pivot, not the complete
original pivot inventory. Initial bar history before retained prefixes unknown.
Four first sampled decisions are warm-only, not trade rejects.14 inter-sample
bars are reconstructed causally from later original archives without publishing
them as new events; this is not evidence of a real feed outage.

This is a retrospective five-trade diagnostic comparison, NOT a full new
opportunity cohort, forward expectancy validation, or a new profitable backtest.
Original actual outcomes are labels only; no old PnL reused as hypothetical PnL.
All34 statuses:5 geometry proposals,13 wait geometry,11 wait trigger,
4 wait forward price event,1 wait active structure. Long-only selected sample
cannot settle short economics; mirrored unit tests check arithmetic only.

47 tests PASS on Windows and NAS stage:8 planner,10 store,15 owner,
10 contract,4 actual comparison tests. Original hashes, missing/duplicate
identities, price drift, authority drift rejected. Whole parsed probes equal.
Comparison decisions and all non-input-hash fields equal; raw probe hashes
differ because Windows/NAS serialization line endings differ. No byte-parity
claim is made.

Live native hashc9b35268, Consumer7667bee5, batch0af5d736 rechecked unchanged
on192.168.100.197. No production configuration, database, process, Collector,
protection or exchange order changed. Research files only local and
`/tmp/successor_impulse_origin_20261010`; temporary SQLite test databases only.

## Root correction still required

Keep price-owned setup identity separate from financial invalidation/stop and
target-plan selection. A parent/child origin is structure evidence, not a
justification to silently replace the strategy's stop. Test those financial
semantics independently on the complete causal opportunity population with
actual costs and V4 management, rather than select only these five old trades,
reuse their returns, or lower the cutoff to let NIL pass. No economic cure or
safe source-policy promotion has been proved by this report.
