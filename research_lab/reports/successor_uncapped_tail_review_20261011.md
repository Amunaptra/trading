# Fixed target versus stop-or-24h: payoff mechanism, not a live cure

## Evidence and paired result

Pinned original 7,884 native price observations, earliest 6,401 hour/side
observations; all ten symbols and 120 archived 5m ZIP proofs retained. Original
native paths reproduced before this single predeclared exit-thesis diagnostic.
No entry, stop, target, asset or month selection. Not a full strategy backtest.

Same common-known rows, including horizon marks for no-touch cases:

| Side | Paired count | Original capped ideal sum R | Stop-or-24h ideal sum R | Capped mean gross price return | Stop-or-24h mean gross price return |
| --- | ---: | ---: | ---: | ---: | ---: |
| long | 3,375 | -282.43 | +341.58 | -0.06172% | +0.01112% |
| short | 2,976 | -188.48 | -747.47 | -0.02478% | -0.12967% |

These sums are overlapping observations, NOT portfolio PnL. PUBLIC references,
raw native stops and ideal price marks are not executable Demo fills. No fees,
funding, slippage, leverage, sizing, PL, capacity or liquidation is simulated.
Different policy censoring is compared only on a disclosed common-known set;
entire cohort states remain available, not silently removed.

## What changed in our understanding

Symmetric hit rate below 50% does NOT rule out trend-tail payoff. Long continued
trends do exist in this source: uncapped ideal R is positive despite many stops.
Earlier fixed-target and PL-versus-original-target experiments did not answer
the question of returns beyond the original target. Thus any blanket claim
that the entry source cannot capture any useful trends would be too strong.

But this is not a robust cure. Long ten-largest-R sum is +574.51R; without them
the paired uncapped sum is -232.93R. The largest 121.8R example is SOL on
2025-06-28, entry 143.43 / stop 143.38: the denominator is only 0.05, so a large
R does not mean an enormous notional return. The ten-largest-price-return long
observations also dominate: excluding them gives gross fractional sum -1.11196.
These are separate dates/symbols, though cross-asset and time dependence remains.

Long uncapped average gross advantage is only 1.1124 basis points per observation
(0.01112%), before any round-trip cost. This is a cost headroom calculation,
not an assertion of current Binance fee settings. Short average worsens to
-12.9674 basis points. Do not generalize the long result into disabling TP/PL
on both sides, and do not select winning months as a new fitted regime gate.

Long uncapped monthly sums are positive 6/10 months; November is -485.82R.
All inspected history is diagnostic, not an untouched holdout. Very narrow
stop sensitivity, executable costs, overlapping ownership and tail retention
need to be reconciled before any economic qualification.

## Root-lane decision

Fixed 2R does truncate some long trends, but simply removing TP does not provide
a demonstrated net-positive execution policy. The economic issue is the
combination of entry quality, initial stop geometry, cost-normalized payoff and
side-dependent exit behavior; not merely a delayed TP or a single missing gate.
Preserve existing SL/TP/PL. No financial policy or gate promoted in this phase.

Next source investigation must identify, at the original decision time, what
distinguishes genuinely expanding continuation from failed range crossings,
using retained volume and structure evidence. Before proposing any new field,
reconcile existing causal/context inventories and prior negative experiments;
do not repeat target grids, freshness gates or outcome-selected cohorts.

## Verification / artifacts

- Producer terminal exit 0, all ten symbols; 12 local/same 12 NAS tests initially.
- Unit-aware readback adds two tests, 14 local/same 14 NAS tests passed.
- First local unit test compared Decimal string padding and failed; fixed to
  numeric Decimal equality. No economic arithmetic or primary result changed.
- Primary result `successor_uncapped_tail_20261011_v1.json` SHA256
  `3f55a0f37cb438040d6ddb57cf9dc90798499d548bd6ca5f9052a2f08990b879`.
- NAS unit readback `successor_uncapped_tail_units_20261011_v1.json` SHA256
  `871a130ad3f3c2ec96b01112479aaba7cb2445ec0c7542b3d7acda9bb0b1612f`.
  Local independently computed groups are identical; implementation hash differs
  because source CRLF/LF bytes differ. Canonical artifact is the NAS readback.
- Local primary byte hash and all 6,401 unique identities verified. Unit
  readback is derived arithmetic on the same paired population, no new search.
- No exchange requests, live service/config/source changes or orders.
- Economic root cure remains OPEN.
