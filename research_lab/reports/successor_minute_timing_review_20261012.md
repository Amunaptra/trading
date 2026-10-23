# Minute timing: improvement is not a demonstrated cure

## Outcome and scope

Cold historical comparison completed on TrueNAS 192.168.100.197, not execution.
Ten assets, 120 pinned monthly USD-M minute archives, February2025–January2026.
After 1600 closed hours of warmup, 143220 hourly/side arms (71610 each side),
including all no-entry/invalidated arms; 16079 plans across three branches.
Evaluation does not cover all twelve input months: initial warmup is excluded.
Every branch uses the same minute-derived tape; earlier entries do not borrow
their still-open parent5m candle's future low/high for stop placement.

| Branch | Long entered / known | Long mean gross / stress bp | Short entered / known | Short mean gross / stress bp |
|---|---:|---:|---:|---:|
| Native5m | 3408 /3394 | -5.3664 /-15.3664 | 2993 /2985 | -2.2483 /-12.2483 |
| Closed1m | 3299 /3284 | -6.0628 /-16.0628 | 2852 /2845 | -0.8632 /-10.8632 |
| Wait parent5m, same stop | 1883 /1866 | -6.0464 /-16.0464 | 1644 /1635 | -3.4290 /-13.4290 |

Stress = fixed10bp deduction, not observed fees/funding/slippage. Mean event
returns are not portfolio cash, independent trades or risk-normalized R.
The whole-branch populations differ; their mean differences are NOT a pure
causal timing effect. Do not replace that distinction with a win-rate story.

## Controlled delay, retained counterexamples

On common-known MINUTE/WAIT plans with exactly the same frozen stop:

- Actual1–4minute wait: long1235 pairs, early -11.9221bp vs wait -16.1027bp,
  difference +4.18054bp; short1085, early -7.86214bp vs wait -15.80161bp,
  difference +7.93947bp. Both early means remain negative after stress.
- Same-time placebo: long630 and short550, difference EXACTLY zero.
- Early-only vs native: long886, short764; native-only: long995, short905.
  They remain in full branches and joint-category output, not discarded.
- Early exits before/equal parent5m close: long80, short74. This is descriptive,
  not a fill guarantee or justification to omit those early trades.
- Minute plans: 4136 STOP_FIRST,1978 TARGET_FIRST,15 horizon marks,22 unknown.
  All unknowns retained with null payoff; no-entry is not zero-profit success.

## Meaning for the source problem

Waiting for five-minute closure can degrade a subset's entry economics. That
does not establish it as the sufficient cause of the system's losses: this
predeclared earlier-entry alternative is still negative, even before stress
in both full side branches. Merely moving the existing source decision to1m
is not qualified for live promotion. The observed crossing/reclaim plus
stop/target geometry has not demonstrated net continuation expectancy here.
This does not prove every breakout strategy fails or identify a universal
causal law. No threshold/indicator/side gate was fitted to rescue the outcome.

The root economic cure remains OPEN. Next source work must distinguish a
genuine continuation setup from a geometrically admissible price crossing;
repeating close-timing sweeps is not justified by this result. Any replacement
must be predeclared and evaluated against winners as well as stops, then fresh
forward execution evidence. Inspected history is not untouched validation.

## Verification and operational boundary

Ten unit checks PASS on Windows and NAS: future parent stop exclusion, completed
boundary availability, exact2R arithmetic/side mirror, controlled same stop,
no hidden five-minute admission requirement, gap/dual-touch uncertainty,
missing horizon, clock continuity, early-only retention, separate placebo.
Independent sealed-output verifier checks ALL143220 identities, full hourly
populations, ALL16079 geometries,2R/known barrier payoff/stress arithmetic,
forward clocks and controlled stop/parent closure. This is NOT independent
raw-archive price-path replay. Full local summary replay is recorded separately
only when completed and equivalent; never infer it from unit tests.

Result manifest SHA cd340fa15974bb35b4a9a2165bce68802374be12cfc4df4a76687f79c0bf6b62.
Summary SHA a79cd2aada6cec4b6cf84080eaed8773ff60844b09f671e8952b19e7f4c1e1d1.
Source native SHA c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224
unchanged at final read. Semantic policy291652 unchanged for comparison.

No new CDN/exchange requests in this study; no Collector/V4/source/config,
services, runtime, orders or financial changes. Cold output and documentation
only. Immutable packet minute_timing_pack_v1 retains per-symbol results,
manifest, summary, verifier proof, contract, tools/tests and this report.
Documentation publication backs up/merges only the new ops sections, preserving
unrelated edits. Rollback needs no trading restart because nothing was promoted.
