# Full 100 owner recovery and attribution correction

## Actual defect corrected

The cold payoff reader constructed client IDs with the literal symbol. Native
V4 instead uses `protection_client_id` for non-ASCII/long names. Three Chinese
symbol CLOSED owners had original SL/TP history but were incorrectly excluded.
Two early FIL/SAND owners used an older schema: exact `verified_protection` pair
and single `exit_order`, rather than newer history/exit lists. All five stored
owners were present; earlier "missing owners" wording was imprecise. They were
unrecognized original-protection evidence, not nonexistent reservations.

The cold reader now uses the native deterministic ID helper and explicitly
reports legacy evidence provenance. It does NOT infer emitted triggers from
the signal or use the latest moved stop as the initial stop. Explicit empty
modern history remains rejected; missing history alone permits the legacy
verified pair. Exact symbol/side/plan hash/quantity and full exit conservation
checks remain. Original 95 row values are all unchanged.

Old immutable 95/5 artifacts remain as historical versions, not current full
attribution. No reservation, closed record, financial code or policy is modified.

## Corrected full population

Geometry: 100/100 stored owners, zero unavailable: 52 stop / 32 PL / 16 TP.
Actual net reconstructed from original filled risk: -22.73645006 USDT.

TP-only optimistic scenario, using the unchanged declared method:

| Side | Count | Actual net | Optimistic TP improvement | Scenario net |
| --- | ---: | ---: | ---: | ---: |
| Long | 48 | -8.03830211 | 5.706121 | -2.33218111 |
| Short | 52 | -14.69814795 | 3.547103 | -11.15104495 |
| All | 100 | -22.73645006 | 9.253224 | -13.48322606 |

This remains hindsight accounting with actual accounting drag unchanged,
not implementable policy/fill simulation. Full source now removes the previous
five-case scope limitation; a different exit policy can also change outcomes.

Original emitted barrier first-touch over 120m for the 52 actual stops:
42 STOP_FIRST, 10 NO_TOUCH, zero TARGET_FIRST. NO_TOUCH is NOT zero excursion,
proof of no actual stop trigger or a hypothetical win; it only means no original
initial barrier touch in that captured horizon. Actual fills and MARK paths are
different evidence. Six formerly selected TP exits were independently read
from exchange; remaining stored-owner joins are not newly exchange authenticated.

Profit-lock comparison still has exactly 14 resolved pairs: unchanged actual
11.4829R versus hold ideal 10.0064R; the recovered PL case is NO_TOUCH.
Thus removing PL remains unsupported. Full exit envelope now 82 inside,
16 adverse outside, two favorable outside; TP subset seven adverse outside
(FIL is the recovered seventh), not only the prior six. MARK envelope is not
contract quote depth or causal venue attribution.

## Root conclusion and next work

The analysis blind spot is fixed at its shared identity/schema reader, not by
dropping Unicode coins or changing an entry gate. It did not cause live stops.
TP payoff erosion is genuine, but even optimistic correction leaves losses;
no profit-lock removal, stop widening or arbitrary gate follows.
The entry economic mechanism remains the primary unresolved source question.
This phase is evidence correction, not a claim the economic goal is achieved.

Artifacts: successor_payoff_geometry_20261011_v2.json,
successor_tp_repair_sufficiency_20261011_v2.json,
successor_initial_exit_path_20261011_v3.json,
successor_protection_payoff_pairs_20261011_v2.json,
successor_exit_price_basis_20261011_v2.json.

Verification: 33 local and same 33 NAS tests passed. Full parsed path, paired
payoff, envelope and sufficiency objects matched across hosts; all previous 95
geometry rows retained exact prior values. The reconstructed full net matches
the original canonical inventory net. No signed/public market request was made.
