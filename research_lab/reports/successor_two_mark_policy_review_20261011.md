# AERO / KAIA: did missing profit-lock cause the stop?

Frozen seven-case cohort selected two cases because verified Public post bars
show favorable excursions over +1R. Selection is diagnostic, not representative
performance estimation. Two anonymous NAS Demo MARK GETs returned full 1m grids
(AERO92 / KAIA114 bars). Windows cover entry-minus5m through the exit minute.
No exchange write, authenticated request, new subscription or runtime change.
Windows overlapping entry/exit are NOT included in reported interior extrema.

| Case | Interior MARK peak | Peak gross cash profit | Current USDT lock | Current hard R lock |
|---|---|---|---|---|
| AERO Short | 1.077489R | 0.984641916 USDT | Below 1.20 USDT | Below 1.20R |
| KAIA Long | 0.943883R | 0.999006120 USDT | Below 1.20 USDT | Below 1.20R |

Both current staged candidates say missing_tiers; both smart candidates say
tp1_not_hit. Frozen owner-history inspection retained only initial SL/TP for
both cases. This is consistent with current policy, not proof the management
writer ignored a qualifying trigger. Current policy/source snapshots are hashed;
independent historical policy ancestry has NOT been proved. MARK 1m extrema
are observations, not exact ticks or fill ordering. Boundary-minute extrema
could include observations outside the trade; they are excluded here.

The first closed-back-inside condition in entry_window_v2 is admission validity,
not a declared post-entry exit. signal_plan_v2 retains frozen_breakout_level;
successor_v4_intent_v2 preserves the whole signal plan, but flat source_plan
publishes stop/target rather than an automatic range-failure exit rule.
Dispatcher reconciles fill/protection/owned exits; management uses its existing
stop policies. No missing implementation of a promised range-failure exit was
established. Adding one now would be a new financial rule, not restoring a
proven lost behavior. Older TP/PL counterexamples prohibit claiming it is a cure.

Cold-code regression repaired: previous turn reused the existing
compare_successor_public_demo_paths.py filename. Original OHLC-block comparison
was recovered from this chat's original patch and restored, with all original
100-case rows/summaries reproducing EXACTLY. New close-return analysis moved to
compare_successor_close_returns.py; previous immutable artifacts/packs retained.
14 local/same14Linux compatibility tests pass; new V2 payload unchanged.
All 16 compatibility and collector tests pass both locally and on Linux.
The two collector tests mock every network request: exactly two Demo reads
and stop after a 429 without retry. No live executable changed.

CLI attempted the same anonymous Demo endpoint on the PC but failed after its
internal retry handling. NAS collection used the existing Demo DNS read adapter.
Do not label the overall turn as only two attempts; the proof's two requests
refer exclusively to successful NAS collector GETs.

Economic remedy remains OPEN. These two stops cannot be attributed to an
unsubmitted qualifying current-policy profit-lock. Do not lower lock thresholds
only to rescue retrospectively selected losses.
