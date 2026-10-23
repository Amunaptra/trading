# LONG RSR Development Discovery Surface V1

Date: 2026-09-02  
Authority: research only  
Validation read: false  
Holdout read: false

## Why this was run

The sealed B3 result combined LONG and SHORT and failed overall. Its disclosed
side decomposition nevertheless contained 148 LONG campaigns with `+20.5661
bp` BASE and `+12.3044 bp` STRESS mean expectancy. B4 correctly created a new
post-hoc LONG identity but then stopped before Validation because a fixed
minimum-campaign rule was expected to be missed. That capacity decision did
not test or falsify the LONG mechanism.

## Development surface

The existing causal engine and cost model were reused. The surface covered all
144 combinations of:

- negative shock magnitude: `2.0, 2.5, 3.0, 3.5 sigma`;
- pre-shock ADX ceiling: `20, 25, 30, none`;
- fixed stop: `1.0, 1.5, 2.0 ATR`;
- maximum hold: `6, 12, 24` closed 1h bars.

Every combination was reported. Ordering is transparent and descriptive:
positive Development folds, STRESS mean, BASE mean and campaign count. It is
not a promotion score.

Machine report on TrueNAS:
`research_lab/reports/long_rsr_discovery_surface_v1_20260902.json`.

File SHA-256:
`6b8d606e1fae362ac57d42051cde8fbf20d6b2eeb61285b0c471c24c770df13f`.

## Result

No combination was positive in all three chronological Development folds.
Eighteen combinations were STRESS-positive overall and positive in two of
three folds. The best descriptive row was:

| Trial | N | BASE | STRESS | Fold 1 | Fold 2 | Fold 3 |
|---|---:|---:|---:|---:|---:|---:|
| `z3.5 / ADX<20 / 1 ATR / 24h` | 100 | +32.4345 bp | +24.1502 bp | +26.8733 bp | +152.0399 bp | -18.6699 bp |

The original B3 LONG geometry was reproduced exactly:

| Trial | N | BASE | STRESS | Fold 1 | Fold 2 | Fold 3 |
|---|---:|---:|---:|---:|---:|---:|
| `z3 / ADX<20 / 1.5 ATR / 12h` | 148 | +20.5661 bp | +12.3044 bp | +84.8893 bp | +79.4117 bp | -44.5158 bp |

The exact reproduction is an implementation-integrity check. The negative
third fold across the entire surface shows that exit/threshold retuning alone
does not solve the problem. The mechanism is **regime-dependent**, not proven
robust and not globally falsified.

## Causal context atlas

A one-axis-at-a-time context atlas was then measured using indicators already
owned by Shared Causal Feature Engine V1. No full Cartesian regime grid was
used. The following individual conditions remained BASE- and STRESS-positive
in all three Development folds:

| Parent geometry | Causal condition | N | BASE | STRESS | Fold means |
|---|---|---:|---:|---:|---|
| B3 LONG | pre-shock `0 <= trend.score < 0.75` | 49 | +85.30 bp | +77.08 bp | +75.9 / +153.5 / +35.0 |
| B3 LONG | decision `mom.decay_ratio.24_72 >= 2` | 48 | +80.58 bp | +72.28 bp | +83.9 / +119.1 / +45.1 |
| robust geometry | pre-shock `0 <= trend.score < 0.75` | 36 | +139.33 bp | +131.08 bp | +56.6 / +256.9 / +90.4 |
| robust geometry | decision `mom.decay_ratio.24_72 >= 2` | 31 | +136.72 bp | +128.29 bp | +110.5 / +182.2 / +134.5 |

These are post-hoc Development observations, not confirmed edge. They provide
the missing architectural chain:

1. Indicator detects a closed-1h downside displacement.
2. Regime layer verifies that the pre-shock state is a mild positive trend,
   not an established downtrend.
3. Exhaustion measurement checks whether short-horizon momentum is extended
   relative to the medium horizon.
4. Strategy enters LONG toward the known pre-shock close.
5. Risk layer owns the ATR stop and target/time exit.

## Conditional candidate and one-shot Validation

Eight bounded Development candidates compared the two conditions separately,
as union and as intersection, under the B3 and neighboring robust geometry.
All eight were positive across all three Development folds. The selected
balance of frequency and stability was `z3.5 / ADX<20 / 1 ATR / 24h` plus mild
positive pretrend OR acute momentum extension: 50 campaigns, `+135.19 bp`
BASE, `+126.85 bp` STRESS, folds `+96.8/+214.1/+99.2 bp`, 9/11 positive months
and 24.4% maximum positive-symbol contribution share.

It was frozen as B5 before Validation with spec payload SHA-256
`c84215d8027fe4ab6fc228c66f981ee7dd0f0c51d2bee3c38c97dcb7b13a7936f`.
The one-shot untouched Validation then produced 23 campaigns and
`NEGATIVE_OOS`, evidence grade `LOW`: gross `-74.4906 bp`, BASE `-92.1553 bp`,
STRESS `-100.6120 bp` and BASE hit rate `8.70%`. All three chronological folds
and all five observed months were negative. This disproves promotion of the
selected candidate. It does not authorize Validation retuning, Holdout access
or V4 integration. Validation report file SHA-256:
`be71d5713f1a918badaae6e05e7ab5c0f743db304d9d297b5bbc086975d81e99`.
