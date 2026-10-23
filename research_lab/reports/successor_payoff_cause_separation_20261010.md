# Payoff cause separation — 2026-10-10

Read-only descriptive comparison. No production settings, service restarts,
exchange requests, new admission gates or economic promotion.

Sources: successor_payoff_geometry_20261010_v1.json and
successor_payoff_geometry_holdout_20261010_v1.json. Select only rows with
chosen_boundary_confirmed=true and route=CLOSED_5M_BREAKOUT. Stored owner
and original protection evidence; not renewed exchange authentication.

| Outcome | Original n | Later n | Original mean net R | Later mean net R |
|---|---:|---:|---:|---:|
| Stop | 19 | 4 | -1.027987 | -1.024909 |
| Profit lock | 20 | 6 | 0.619385 | 0.399287 |
| Target | 8 | 0 | 1.454228 | unavailable |

The winner mean fell from 0.857912 R to 0.399287 R. Algebraically, removing
the original target/profit-lock outcome mixture accounts for 0.238527 R;
the change in the profit-lock group mean accounts for 0.220099 R. This is
an accounting decomposition, NOT a causal counterfactual: changing exit
policy would also change which trades belong to each group.

For profit-lock exits, initial filled risk averaged 1.978874 USDT originally
and 1.940965 USDT later. Average accounting drag was 0.061328 R and
0.059023 R respectively. Thus a shift in average initial risk or accounting
drag does not explain the observed profit-lock deterioration. Distribution,
tier selection and market paths still need individual-owner evidence.
The linked stop-trigger level averaged 0.648376 R originally and 0.477900 R
later; net exit averaged 0.619385 R and 0.399287 R. Do not confuse the
linked exit stop level with the earlier activation threshold or maximum
favorable excursion.

Confirmed stop group severity is approximately unchanged. This does not
explain why continuation failed, and cannot justify widening stops or
turning all exits into a fixed-R ladder. Prior excursion evidence makes
such a blanket ladder particularly unsafe for existing winners.

Live source SHA rechecked on TrueNAS .197:
bafbb3b9ac6cd21c204cc0d38428e8ed908ac9d551fbf16062335f497f082ae4
for execution_layer_v4/profit_lock_mirror_once.py. Containers observed
running; this is process availability, not an exchange protection proof.

Live configuration also re-read: USDT profit-lock enabled/primary, no 5m
tier profile; timeframe fee map has 15m/1h/4h/default=0.08 USDT, but no 5m.
Native resolver uses map[profile] OR scalar fee_buffer_usdt, not map[default].
The scalar is absent. Therefore this resolver selects zero for a 5m plan,
despite the explicit default map value. This is a separate default-resolution
inconsistency, not proof that it caused the stop losses or winner deterioration.
Any repair must preserve explicit zero overrides and leave tier thresholds
unchanged; changing a zero override via truthiness would create another bug.

Next: correlate each selected winner's actual tier/stop updates with its
causal price path and original risk; separately examine failed first-cross
continuation. Do not claim the absence of targets proves that profit-lock
prevented targets: that requires an explicit counterfactual path study.
