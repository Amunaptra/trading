# Confirmed source contract defect: extension ceiling is structurally tautological

## Exact finding, not a fitted loss explanation

Original entry policy stop_structure_bars=3,max_entry_extension_r=1.
For signed displacement D=side*(entry-level), anchor A=side*(level-stop),
the emitted stop risk R=D+A and extension=D/(D+A).
Both source routes structurally ensure A>=0, therefore 0<extension<=1.
The default condition extension>1 cannot reject either route.

BREAKOUT: first closed cross implies previous close is on/inside the level.
The three-bar stop includes that previous bar. Its low<=close for long, or
high>=close for short, places stop at/on the opposite side of frozen level.
This proof does not require assuming signal open equals previous close.
RETEST_RECLAIM: accepted current candle must wick to/on the frozen level;
the stop includes the same candle, again ensuring A>=0.
Proof is conditional on the stated source routes and default stop count;
it does not assert every conceivable financial geometry has extension<=1.

All2,286 original native pattern sources reproduce the exact identity and
automatically satisfy the ceiling:1,015long breakout/198long retest/
862short breakout/211short retest. This includes WAIT_GEOMETRY as well as
ENTRY_WINDOW_OBSERVED; it is NOT2,286executed trades. Maximum observed
displacement from frozen level:6.8374%long breakout,3.8813%long retest,
4.4787%short breakout,1.5376%short retest. These are local-level distances,
not full impulse return. No future outcome is consumed by this audit.

Unchanged native function regression accepts first long closes110,200,10000
against frozen base high101, stop99 and adequate independently supplied room.
These are synthetic contract counterexamples, not liquid market trade examples.
All have extension<1 even while displacement increases arbitrarily.
Changing stop99 to50 reduces extension for SAME entry110/level100; price
displacement and freshness did not change. Stop-scaled extension measures
where the entry lies within planned loss geometry, not impulse consumption.

## Correction implemented in an inert source component

entry_displacement_v3.py has no live caller and no executor authority.
It computes signed displacement price/% plus normalization by frozen PRETRIGGER
12-bar base width and mean high-low range. It never consumes a stop or changes
SL/TP. The signal candle's range cannot inflate its own normalization scale.
Mean high-low range is NOT ATR. Complete source grid, level identity and
receipt visibility are required; missing/conflicting scale is UNAVAILABLE,
never zero. It deliberately leaves impulse_freshness=NOT_IDENTIFIED: physical
local displacement is not a larger impulse's age, phase or expected return.
No threshold, new gate, side veto, source admission or financial rule is added.

This eliminates the semantic coupling in the replacement evidence contract,
NOT yet in the live legacy contract. Live source SHA remains unchanged.
An independent displacement is necessary to stop claiming risk geometry
proves freshness, but it does not prove small displacement predicts profit.
Prior first-cross/pullback/context/shape and exit research remains applicable;
do not fit a smaller gate to these already-inspected stopped trades.

## Verification

Seven coupling tests include both directions, large displacement, widening
stop, equality boundary, counter-geometry, corrupt source metric and ACTUAL
unchanged native function. Five independent-scale tests cover both directions,
own-candle-scale exclusion, missing/future receipts, immutable inputs and level/grid.
Same12tests PASS local/NAS using staged module injection only. All2,286cold
audit rows byteidentical, SHA8883701bc81f1255cfedf556ff5e92c4d7028693d26e9838c12aaaae8ad99e5e.
Pinned inventory de2fa0984869c7dbdcf1b13c24e400248100af6f5cf62c7363bf81cb239c406c.
No archive reread, API requests, runtime/config/Collector/V4/service/order edits.
Cold extension_coupling_pack_v1 only; tools/module not promoted to live imports.

## Root scope and next step

This is a proven specification defect, not statistical speculation: the promised
default overextension guard is non-discriminating BY CONSTRUCTION. It explains
why that guard cannot prevent chase; it does NOT establish why every stop happened,
or show that replacing the metric creates economic continuation edge.
Continue source design by separating immutable setup/impulse identity and phase
from risk geometry and local displacement. Existing causal lifecycle observers
must be reused rather than rebuilding another shadow stack. Any replacement
needs prospective/uninspected economic evidence, not more thresholds on this cohort.
Economic cure OPEN. Do not claim the requested whole-system remedy complete.
