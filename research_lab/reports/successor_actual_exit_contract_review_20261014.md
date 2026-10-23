# Actual cash, management contract and fee-profile repair — 2026-10-14

## Production change: a proved fee-default lookup defect, not a new entry gate

The live manager read timeframe-specific fee buffer or a scalar, but ignored
`fee_buffer_usdt_by_timeframe.default`. Current5m had no specific mapping, so
configured.08 became0. A regression test failed on the original module. The
resolver now uses explicit timeframe (including zero), then map default, then
legacy scalar. No new amount, tier, entry rule, risk budget or side ban was set.

Applied at2026-10-14T06:21:12.040Z (09:21 Europe/Bucharest), under the SAME V4
write lock and outside the entry corridor. No process/App/service restart or
direct exchange operation. Existing natural management may make its normal
owned stop updates under the corrected fee calculation; this is not a promise
that economic outcomes or locked net cash are guaranteed.

- Old module:bafbb3b9ac6cd21c204cc0d38428e8ed908ac9d551fbf16062335f497f082ae4
- New module:3f14b9e0de1a553aa39cfc5df9af08374d19440beffc0ffdc92191ec922cad01
- Host backup:`/mnt/SlotEng/Project/trading/backups/profit_lock_fee_profile_20261014T062112Z`
- Container backup:same suffix under`/srv/ai-server/trading/backups/`.
- Apply:`deploy_profit_lock_fee_profile.py --apply`; rollback requires its exact
  recorded backup via`--apply --rollback <container-backup-path>` and revalidates
  code/config pins. The sealed pack retains this helper for recovery after/tmp
  disappears. Do not restore unrelated files or reset the checkout.

37 tests in the live Docker image PASS, zero skipped; Windows same suite29PASS/
8platform skips. Safety/read-preparation/TP2/no-network management tests included.
Initial receipt write lacked container-stage permission; tests reran as root.
Initial root append-open of another UID's/tmp lock was blocked by Linux
protected_regular; corrected to r+ on the EXISTING lock, not chmod/replacement.
An entry-corridor preflight refused before any live write. Final apply passed.

Natural06:23:06Z manager projection shows BEAMX/Q/OP/QNT, all successor5m,
fee_buffer.08, no private-read errors. Live verification checks new code and
unchanged settingsa5e4/nativec9/Consumer7667/batch0af. Four inherited reservation
IDs are in the deployment receipt. No closed history reset. Source-role V3.2
research remains COLD; it was NOT promoted by this manager repair.

## Refresh actual results rather than repeat rejected flow models

Existing conditional flow, joint participation and price-impact reports were
read first. No feature/lambda/threshold rescue run. Latest frozen canonical
snapshot06:23:23Z:391 clean successor closures net-55.87544118USDT excluding
separately reconciled funding. Original204 remain-48.09773806 unchanged;
later187net-7.77770312. All-history673 JSONL/DuckDB full parity is a different
population, not391. Runtime ACTIVE_DEMO,4recorded filled reservations,0initial
read deadline expirations/pending jobs; NOT a new signed exchange inventory audit.

| Frozen new closures | Long net | Short net | Combined net |
| --- | ---: | ---: | ---: |
| 17after prior17:07:29Z snapshot through22:28:40Z | +.25118928 | -3.87909982 | -3.62791054 |
| Following26 through06:23:23Z | -.60006085 | -7.13135123 | -7.73141208 |
| Combined43 | -.34887157 | -11.01045105 | -11.35932262 |

43/43 owned entry, originalSL/TP and closing protective-child cash identities
match. All43closed BEFORE the fee fix. Do not credit or blame the fix for them.
First22:26:45Z capture caught ZK25sec after close, before owner exit evidence
settled. That first attempt failed closed in the analyzer; later22:28:40Z capture
has complete evidence. No cash row was discarded or fabricated to pass.

17closure stops: exact actual-trigger risk11.747089, actual gross stop loss
11.590160; net fills were.156929 favorable versus trigger-price arithmetic.
Next26 stop fills also aggregate favorable.252393, although some individual
fills adverse. Exit price versus conditional trigger is not guaranteed slippage
or measured trigger latency: Mark/contract basis and exact trigger ticks absent.
The first17 TP fills give back.679204 versus trigger-price arithmetic; profit-lock
fills include both favorable and adverse cases. No uniform broker-latency story.

## Actual payoff and sizing, not the nominal2R target

For first17, short positives average.4953R and losses1.0737R against actual
initial exchange-stop risk. Repeating those magnitudes needs68.43%positive
outcomes arithmetically; observed3/7. This is not a future win-rate forecast or
permission to ban shorts. Comparable long magnitudes1.1892/1.0591R, observed5/10.

Of17,15opened after the recorded consumer-process start. Their gross+.092589,
recorded fees1.26457924, net-1.17199024. NetR sum+.196051, yet actual dollars
negative: exact risk/return-weighting term-1.42593910USDT. This is a decomposition,
NOT executable equal-risk resizing, stable alpha, or authorization to invent a
fixed cash budget. Selected100notional with varying stop fractions gives varying
cash risk; leverage changes collateral, not that basic price-loss arithmetic.

Current5m has no explicit staged-R tiers (`missing_tiers`). It uses existing USD
primary/fallback hard-R behavior. Current actual functions, at the SAME+1.2R
synthetic move and100entry notional:

| Initial cash stop risk | Chosen existing rule | Protected gross R |
| --- | --- | ---: |
| .5 / 1USDT | Hard-R fallback | .75 |
| 2USDT | USD primary | .665 |
| 5USDT | USD primary | .416 |

Both sides mirror exactly. This is intentional scale dependence of a mixed-unit
policy, not proof a short implementation is broken. No tier was changed. A fixed
2R-or-SL historical source label is not a replay of this management contract;
it neither proves nor disproves live-policy expectancy. Expected return must not
be confused with the2R target distance. Earlier100trade hold-to-TP evidence did
not justify removing profit-lock; that rejection remains respected.

## Existing Mark excursion evidence narrows the stop hypothesis

Reused existing `profit_lock_peaks.json`, no new telemetry or API. Exact identity
comes from each owned source plan (`successor_v2:<candidate>`), no symbol fallback.
43/43 retained;42peaks inside the owned interval, ONE TP peak outside is flagged.
Initial extractor used the legacy cpc_v2 prefix and matched0; corrected to the
actual owned identity before interpretation. Both captures retained.

All24original-stop outcomes have observed peakR between-.1922 and+.8767;
none has observed peak cash>=1.20USDT. Thus no recorded hard-R or USD activation
opportunity was present in those sampled observations. This does NOT prove the
trade never went higher: first observations lag entry10.727–35.266seconds,
polling misses ticks and complete original Demo Mark paths are unavailable.
Do not blame over-tight profit-lock for these24 original-stop outcomes from
this evidence. It remains relevant to realized winner magnitude, not a proven
cause of every loss. Signal follow-through remains inadequately qualified.

## Funding is separate cash and not a retrospective gate

Following26 reconciled as-of funding totals-1.89170302, NOT included in the
canonical net above. ARC short alone-1.86302143, making its retained as-of total
-4.67875550. Interval23:20:08Z..00:01:10Z; final settlement false.
Read-only pre-entry public cache contains29 historical settlement observations;
latest20:00Z rate-.00223597 (-.223597%). These are PUBLIC past settlements, NOT
the upcoming Demo rate. The later large charge was not proved knowable at entry.
No retrospective funding veto installed. Holding costs must be represented in
economic qualification, with known versus uncertain costs explicit.

## Verification and next root work

23actual-cash/economic tests PASS both platforms, full17/26 cash analyses equal;
economic rows/groups equal with raw parent-file line-ending hash differences
retained. Synthetic scale probe equal across platforms. All entry/exit policy
changes, gate fitting, notional/risk resizing, side disabling and management-tier
tuning were avoided. Only the proved fee lookup bug was deployed.

Next freeze and replay the ACTUAL5m management/sizing/cost contract jointly with
the candidate source, explicitly bounding missing tick/order/holding-cost data.
Do not repeat another signed-flow model or call simple2R price paths the full
system. Existing source directional advantage remains unproved; root-remedy
goal OPEN. The fee fix is completed, the whole loss problem is NOT.
