# Native selection quality: matched public paths, not new gates

## Outcome of the fixed comparison

All2286 original pattern-observed controls retained.2267complete120m closed-public
paths,19UNKNOWN. Same154actual-cohort clocks, all original entry facts unchanged.
Each primary cell has SAME close, side and membership/feed/entry-policy hashes;
EVERY row in both groups has a complete path. Equal cell weighting, no dropping
an inconvenient unknown row within a cell. This is conditional sampling at the
actual170cohort clocks, NOT all-market independent portfolio expectancy.

| Original comparison | Complete paired cells | Selected signed120m mean | Waiting signed120m mean | Difference |
|---|---:|---:|---:|---:|
| Structural long | 96 | +0.010470% | -0.156217% | +0.166687pp |
| Structural short | 90 | -0.465198% | +0.043311% | -0.508509pp |
| Market/cost long | 25 | +0.267800% | -0.032724% | +0.300523pp |
| Market/cost short | 16 | -0.522494% | +0.269152% | -0.791646pp |

Signed negative for SHORT means price went UP against the short direction.
Both populations use original PUBLIC signal-close reference for this comparison;
not actual fill, not selected current-book VWAP versus rejected signal-price.
These are price returns after120m, NOT realized cash PnL, target/stop hits or2R
success rates. Close-only cache cannot resolve intrabar barriers/exit ordering.

Structural283cells:93one-group-only and4incomplete omitted;186complete paired.
Market194cells:152one-group-only and1incomplete omitted;41complete paired.
Selected short better in39/90structural and5/16market cells. Median short
differences -0.280886pp and-0.670733pp, respectively. Not one mean-only outlier
explanation, but overlapping cells/day dependence means NOT a formal significance
or causal-effect claim. Structural short daily mean differences positive onOct06,
negative onOct05(singlecell),Oct07,Oct08,Oct09,Oct10. Oct10short median difference
is positive despite negative mean: preserve this counterexample/tail sensitivity.
Long structural median difference approximately zero,48/96cellsbetter; its mean
improvement does NOT establish a stable profitable long strategy. Market long
16/25better; no live economic promotion from small conditional cells.

## Original geometry: explanatory profile, not a fitted replacement

Separate exploratory profile reuses exactly these paired cells and original
geometry. Market-selected short stop distance averages1.515317% of entry versus
0.311460% for market-wait short; long1.108222% versus0.425015%. Equal-cell means.
At hypothetical100USDTnotional these original price distances correspond roughly
to1.515/0.311USDT stop risk before costs/fill differences, NOT exact actual losses.
Leverage changes margin, not this fixed-notional price-distance cash risk.

Cost_R = estimated cash roundtrip cost / cash stop risk. Thus, at comparable
notional/fees, a wider stop makes cost_R smaller. The existing cost feasibility
test mechanically favors wider-stop setups; that is not proof those setups have
better directional expectancy. In these short cells, selected movements are
worse as well as wider-risk. This supports inspecting admission's economic
semantics/risk normalization, NOT loosening cost floors or moving stops.

Structural short extension means nearly equal:0.273778R selected versus0.275070R
waiting. The recorded extension value alone does not separate these populations.
Room means5.134601R versus0.629215R reflect the rule's own selection, not predicted
payoff. Do not claim a causal fix by swapping thresholds or shorting all waiting
rows. Waiting short raw median remains adverse in the wider unpaired sample.

Earlier original170/source proof rules out wrong-owner explanation for this
frozen cohort. This new evidence locates adverse short selection BEFORE V4 fills;
it does not prove execution is universally flawless or explain every loss.
First inspect the exact cost/geometry-to-plan semantics; preserve long controls.
No blanket short disable, inverse-long conversion, risk cap or financial edits.

## Verification and operations

Seven path tests+three geometry-profile tests pass locally and sameNAS. Independently
recomputed ALL2286 price paths using separate close-grid arithmetic; full rows,
groups and paired cells replay equal locally and NAS. Geometry profile full bytes
equal local/NAS. Native entry source unchangedc9b35268...0224. No extraHTTP/archive
scan/Collector/subscriptions/config/service/V4/exchange mutations.

Canonical NAS result SHA86a8d873a849c6da7ee1562bb345b1c3a488b34217f84518cfe9885266150379.
Geometry profile SHA93464c81bc2fab5063c54e50794319b3467418b0cec0a05861a15beb9ed78c05.
Contract SHA54bdf8a94b2d0a7b8cb2caaf5871bf1809689d732b55451d19f85841740d5aae.
Inventory/cache remain the pinned parents, same captured097a50c8...9764head.
Local initial JSON had WindowsCRLF:SHA8460a8...3f1c. Removing line-ending difference
produces exactly canonical NAS bytehash; retained .local_crlf.json variant.
First NAS verifier failed only because it pinned local byte formatting. No producer
restart; canonical raw download and independent complete replay confirmed equality.
Cold serializer now explicitlyUTF8/LF for future portability, no numerical changes.

Cold pack native_selection_paths_pack_v1 only. Ops docs backed up/section-only
merged, unrelated live edits retained. Economic cure still OPEN. Next root lane:
cost/geometry admission can prove feasibility but not directional quality; inspect
which source/plan semantics need correction, rather than another horizon/score gate.
