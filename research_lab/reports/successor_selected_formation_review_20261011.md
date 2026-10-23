# Selected versus waiting formation: stronger crossing is not better continuation

## Evidence

Original2286 pattern controls retained;2284 complete causal close phases,
2UNKNOWN. No new archive scan or HTTP. Four pre-entry measurements use only
original closed prices/receipts. No raw OHLC, volume or intrabar-order inference.
This differs from the previously completed actual-only154 candle-shape study:
the comparison now includes original waiting controls at the SAME clock, side,
policy versions and native source route, not only closed executed trades.

Formation-only matched cells:82longbreakout/16longretest/81shortbreakout/27shortretest.
Each feature excludes224one-group cells and2incomplete original cells. Flat-path
efficiency would remain undefined; it is never normalized to zero.

For the primary interpretation also require original fixed120m PUBLIC paths:
81longbreakout/16longretest/79shortbreakout/26shortretest,202cells. Four complete
formation cells have incomplete original path cells and are retained as omitted.
This is NOT the previous route-only203 complete-cell population:one short
breakout path cell lacks complete causal formation. Never mix those counts.

| Source / side | Same cells | First-cross selected % | First-cross waiting % | Future selected % | Future waiting % |
|---|---:|---:|---:|---:|---:|
| Breakout long | 81 | +0.643047 | +0.640750 | +0.002599 | -0.046052 |
| Retest long | 16 | +0.541912 | +0.452492 | +0.284369 | -0.296709 |
| Breakout short | 79 | +0.791566 | +0.650312 | -0.286874 | +0.028563 |
| Retest short | 26 | +0.749393 | +0.369836 | -0.125704 | +0.172036 |

All measurements are side-signed; positive first-cross short means downward
price movement in short direction. Future values are equal-cell mean signed
price changes over120m, NOT net PnL, fills, portfolio return or2R hit rates.
No future return value/sign chooses a cell. Full selected/waiting membership
counts are checked before joining the two independently frozen artifacts.

## What this changes in the root investigation

Selected short sources have LARGER initial downward crosses but WORSE subsequent
price paths than waiting sources in both routes. A strong directional crossing
does not qualify sustained continuation. This rejects describing original source
selection as empirically momentum-qualified merely because a price level broke.

The base trend explanation is not uniform:breakoutshort selected base movement
is stronger than waiting(+.571935% vs+.450289%), whereas retestshort is weaker
(+.263141% vs+.852521%). Signed base efficiency also changes contrast direction:
.132354 vs.113750 breakout; .138745 vs.257014 retest. Therefore adding a generic
base-trend/efficiency veto cannot be justified from these group means.

Initial-cross magnitude is a DESCRIPTIVE association with source selection, not
a causal demonstration that reducing it makes entries profitable. Equal group
means across coins do not measure within-coin predictive effect, and could
reflect different volatility/liquidity/source geometry. No smaller-cross cutoff,
short disable, reversal signal or arbitrary indicator gate is promoted.
The signal model verifies crossing/geometry, not expected continuation; fixing
that needs an economically validated source mechanism, not stronger execution
guards. The actual cash-risk/exit/cost findings remain separate and unchanged.

## Next action boundary

Do not repeat the actual-only body-strength/base-efficiency tests, or fit a new
cutoff to these already-inspected outcomes. These original paired source cells
can test a declared SOURCE mechanism against waiting controls, but descriptive
means alone do not supply one. Preserve the observed first-cross/stop-risk/cost
selection relationships when defining the replacement; do not remove one rule
and call the remaining source economically validated. Any replacement must be
evaluated with full original payoff/costs on uninspected chronological evidence,
including failures, rather than promoted from successful eventual crossings.
Economic cure OPEN; no live source/risk/SL/TP/order rule changed.

## Verification and integrity

Same11 tests local/NAS PASS. Initial join fixture shared a mutable policy dictionary
with its control, so the changed-version test changed BOTH fixtures; deepcopy
fixes that test fixture only. No join calculation or financial rule changed.
Full artifact byte parity:
- formation:d904bbee96f4bb73ce412e5f1c891a19ea00aaf203ed0671d606d01647722689
- samecells:0700e1d862ed7353bcc825bf09a250f9280b1790787eb4d0ff9b28b2fdc713ce

Inventory de2fa098...406c/cache897715...2822 frozen; source-role parent1e72df...2741.
Original native entry SHA c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224
remains unchanged. Cold selected_formation_pack_v1 only; no live import/config/
service/Collector/exchange edits. Ops-only document merge backs up and preserves
unrelated content. Rollback:restore documents from publication backup; inert
research evidence need not be deleted and cannot execute trades.
