# Hourly price ancestry — 2026-10-10

Previous hourly-reset analysis linked earlier executed trades in the selected
cohort. This audit instead examines ALL archived price bars at one, two,
three and four preceding hourly cutoffs, whether or not any trade occurred.
Each earlier level is its own twelve-bar high/low; first closing cross and
subsequent closed failure are tracked causally through the current signal.
Post-cutoff receipts rejected; gaps/conflicts UNKNOWN; future bars excluded.
Current recorded level and first-cross clock are also reproduced.

This is not a full prior tradeable-signal replay. Earlier liquidity, barriers,
fees/book and execution approvals are NOT reconstructed. An unfailed old
price crossing does NOT prove that the current higher/lower range is an
invalid new base, that both belong to one impulse, or that a prior profitable
entry was executable. No rejection rule is proposed.

Original 100 records: 41 have an observed surviving prior-hour price cross
(24 stop, 11 profit-lock, 6 target; net -12.16527102 USDT). 56 have no such
cross in four complete hours (26 stop, 21 profit-lock, 9 target; net
-11.58627390 USDT). Three have incomplete history; no earlier cross is
observed in their available slices, but absence is UNKNOWN.

Original first-cross-only subset: 37 surviving-old-cross cases have 20 stop,
11 profit-lock, 6 target, net -8.32178898 USDT; 46 no-old-cross cases have
18 stop, 19 profit-lock, 9 target, net +1.64126938 USDT. Three first-cross
cases remain ancestry-UNKNOWN. Descriptive, not a fitted or tradable filter.

Later 15 records REVERSE that apparent separation: five surviving-old-cross
cases have one stop/four profit-lock and net +1.49441344 USDT. Ten no-old-
cross cases have seven stop/two profit-lock/one target and net -9.97242656.
Even restricting later cases to first-cross only leaves the no-old-cross
group negative (seven, net -6.45891111), while the five surviving group is
positive. Thus absence of earlier crossings is not a supported remedy.

What is demonstrated: calendar-local first crossing does not establish
first-ever market movement. What remains unproven: this clock distinction
caused the losses or persistent ownership alone repairs economic expectancy.
Do not deploy an ancestry gate or silently relabel native setups as bugs.

Six local/same six Linux tests passed. Both full parsed reports (100/15)
match across hosts, including source hashes, per-hour paths and all groups.
Tools audit_successor_hourly_price_ancestry.py and its test companion.
Sources/reports are cold and bounded at 32 MiB. No new exchange requests,
Collector changes, runtime modifications, restarts or financial writes.

Next: establish a causal economic base and executable entry process rather
than optimize this hourly-age proxy. Existing compression/volume proxy and
blanket exit remedy were separately unsupported; those conclusions stand.
