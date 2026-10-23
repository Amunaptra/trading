# Price-owned 5m origin and unselected births — 2026-10-10

## Result, not a promoted remedy

A stop-independent, hour-independent two-turn origin observer was implemented
as cold research. It is NOT imported by live feed/entry/V4. Its declared convention
is H->L->closed H cross for long, mirrored for short. Turns use strict two-left /
two-right confirmation; this is one causal geometric interpretation, not the
uniquely true market impulse. It does not require waiting for four turns, add a
regime veto, choose an entry direction, or place/change financial orders.

Original 100, later 15 and new43 are all retained. 154 are measurable; four remain
UNKNOWN (two price conflicts, two gaps). No missing origin is assigned age zero.
Active source legs in original100 have median cross ages 130min long / 140min short;
later15 85min / 132.5min; fresh39 active legs 92.5min / 125min. The native extension
measure is generally small despite these ages. This establishes a distinction
between calendar-local crossing and this price-owned leg clock. It does NOT prove
that all old legs are exhausted, that all these entries are late, or that age caused
losses. Winners share old legs, and one fresh target trade follows a failed origin.
Do not promote an age/failure gate.

## Testing the earlier origin without selecting natural winners

The prewritten `successor_two_turn_origin_contract_20261010.md` fixes all archived
522 symbols, every observable birth, native-style last-three-bar stop, 2R target,
120-minute follow-up. Reused verified archive contains 45414 committed receipts;
its full SHA matches the reconstruction proof. No new market/exchange request.
Original later hourly barriers are not retroactively used at an earlier birth.

1219 births (591 long / 628 short) are retained:

| Side | Target first | Stop first | No touch | Censored | Ambiguous / gap |
|---|---:|---:|---:|---:|---:|
| Long | 86 | 272 | 99 | 106 | 28 |
| Short | 98 | 254 | 192 | 46 | 38 |
| Total | 184 | 526 | 291 | 152 | 66 |

Resolved-only ideal means: long -0.2793R / short -0.1648R; with assumed 10bp
two-way stress, -0.4736R / -0.3868R. These are conditional touch statistics, not
complete strategy expectancy or actual net fills. No-touch/censored/ambiguous cases
are neither dropped silently nor counted as wins. First partial-bar touches,
opening gaps and same-bar SL+TP have explicit non-fill ambiguity. Unknown pre-window
history remains explicit. Events may overlap; no portfolio constraint, profit-lock,
book, mark/contract basis or execution simulation is supplied.

Thus merely moving entries to this earlier two-turn birth is NOT an evidenced cure
on this archive. A tiny extension-R ceiling and a newer clock alone do not supply
directional expectancy. No threshold was searched after looking at outcomes.

## Verification, ownership and next work

16 local and same 16 Linux tests PASS (8 observer, 4 causal prefix, 4 payoff).
Full parsed reports equal across hosts, including source/module hashes and all rows.
NAS containers observed up8h; capture/feed/UI/Collector report healthy. This is a
container snapshot, not independent exchange protection verification.
Zero exchange requests, hot-code/config/service/Collector writes or financial changes.
New43 accounting remains canonical, not re-queried exchange settlement proof.

- Origin report SHA eecb59a31ba29609d2d296df8127ba7d257ea03eabf380ded9d1e825c91caf38
- Birth payoff SHA 1001785f60e1535ead6025c89ddd1d99c9712dbc91684a58227a3bf0edfe504c
- Archive SHA a4d35e7f12be630e4c9c41488937fa766179944be8effdf192b3be50c157b433

Cold pack preserves sources, code, tests, contract and report checksums; operational
documentation publication uses timestamped backup and unrelated-section preservation.
Rollback is cold module/report removal or archived docs-section restoration; no live
financial module was replaced. Existing V4 protection remains untouched.

NEXT: use the existing longitudinal data to evaluate price-owned origin families
across time/regimes, retaining all events and predefined costs/geometry. The short
archived window is not enough to establish a universal edge or infer universal
failure. Do not repeat an age/stop/first-cross gate as a remedy. Source qualification
and operator-approved dollar/equity risk sizing remain separate requirements.
Economic remedy OPEN; persistent goal ACTIVE.
