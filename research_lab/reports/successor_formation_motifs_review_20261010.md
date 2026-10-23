# Formation identity replay: geometry is not entry expectancy

Status: research only; source semantics implemented, economic remedy OPEN.
No live entry policy, threshold, V4 protection, Collector or financial change.

## What was implemented

`formation_motif_v3.py` observes four alternating confirmed 5m turns,
freezes their original identity and outer boundaries, distinguishes first cross,
old continuation and failed attempt, and requires separate turns for a child.
All five geometric archetypes remain observable. There is no winning-shape gate,
entry, stop, target or executor authority. Four turns define this motif only;
they are NOT a mandatory waiting condition for every future entry strategy.

The failing resource-history test initially created a genuine fourth turn
before its long plateau. Repeating identical OHLC fixes the fixture without
changing the observer or its market rules. 13 observer +5 replay tests PASS.

## Full retained cohorts

Report: `successor_formation_motifs_20261010_v1.json`.
Original 100 are fully accounted: 97 classified, 3 UNKNOWN (one price conflict,
two gaps). Later 15 all classified. UNKNOWN is not a loss or a rejected trade.
Existing closure labels and net values are retained, not simulated returns.

| Relation at native signal | Original 100: n / SL / PL / TP | Later 15: n / SL / PL / TP |
| --- | --- | --- |
| First motif cross at native signal | 17 / 10 / 6 / 1 | 4 / 3 / 1 / 0 |
| Older same-direction cross | 18 / 9 / 7 / 2 | 3 / 1 / 2 / 0 |
| Prior motif attempt failed | 33 / 17 / 11 / 5 | 3 / 2 / 1 / 0 |
| Inside observed motif, no cross | 29 / 14 / 8 / 7 | 5 / 2 / 2 / 1 |

First-cross subsets have existing net -5.15015110 and -5.90192794 USDT.
Even matching a causal first cross does not establish positive expectancy.
Rejecting old/failed motifs would also remove real winners. No such live filter
is justified by this replay. Do not call this a repair of the economic losses.

## Evidence limits

Every row starts from its retained causal price prefix, not a continuously
persisted global formation history. Relations describe that prefix only.
Receipts must be present by the native cutoff, but this is NOT a replay of
actual worker arrival/recovery timing. Two-right pivot confirmation is explicit.
Outcome information and post-signal bars cannot change the observed structure.
Both cohorts have already been inspected and are NOT untouched holdouts.

These classes describe price identity; they do not authenticate order timing,
funding settlement or counterfactual entry fills. No profitability claim follows.
All 100 actual fills were independently verified in the separate full-cohort
fill audit; the three UNKNOWN geometry cases do not reopen that settled audit.

## Next source-level work

Use continuous unselected event history to observe motif births and FIRST crosses
before selecting any candidate. Separately declare causal entry/invalidation/
target geometry and transaction-cost treatment, then evaluate all archetypes and
both directions without replacing bad cohorts, selecting winning hours, or
turning retained winner labels into a new gate. The four-turn motif must not
silently become the only allowed kind of preparation. Preserve V4 ownership,
protective order reconciliation and canonical closures.
