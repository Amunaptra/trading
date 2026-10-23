# Fresh closure source ownership and timeframe review — 2026-10-10

## Scope and evidence

All 43 previously frozen unseen natural closures are retained: 39 opened and closed
after the fixed cutoff, plus four preexisting/delayed closures. No outcome selection.
The read-only journal reader froze one durable head and verified 537899 records /
1632244290 committed bytes across 25 segments on October 9–10. Each record checksum,
the cross-partition predecessor chain and the terminal frozen head match. Genesis
before the first retained partition is NOT independently verified. A torn/future
append beyond the captured terminal byte boundary is not a decision input.

Exact original evidence IDs, original receipt cutoff and frozen policy identity
join all 43 patterns and contexts; context conflicts: zero, missing six-hour prebar
windows: zero. One used 5m price conflict remains explicit UNKNOWN for native replay.
No missing context is replaced by a zero signal. Frozen policy identity is the
runtime's sorted-JSON semantic SHA, distinct from the policy file's raw byte SHA.

## What this establishes

42/43 native decisions reproduce the original route, clock and entry/SL/TP geometry.
The remaining conflicting price case is NOT counted as reproduced or safe.
Removing hourly movement/momentum fields or zeroing 5m volume changes none of the
42 reproduced decisions (20 stops, 13 profit-lock exits, nine TP exits).
This confirms field consumption, NOT that adding those fields cures losses.

Hourly `movement` uses hourly EMA age and 1.25 x hourly ATR risk; native entry uses
the current closed 5m candidate and last-three-5m-bar stop. They are not interchangeable
impulse ages, extension-R denominators or remaining-room-R denominators.
Example: frozen ZK long context has 22 hourly impulse bars / 4.6934 hourly extension R,
while native entry extension is 0.3267 of its 5m stop distance. This is a semantic
ownership mismatch, not proof of a late or invalid trade by itself. No automatic
hourly gate or hand-fitted threshold was added.

## Risk-aware descriptive context partitions

Among genuine later entries:

| Context relative to side (1h / 4h) | Side | n | Net USDT | Sum observed net R |
|---|---|---:|---:|---:|
| Aligned / aligned | Long | 12 | +1.6881 | +1.5473 |
| Opposed / aligned | Long | 3 | -5.3399 | -3.5268 |
| Opposed / opposed | Long | 4 | +0.9848 | +1.8327 |
| Aligned / opposed | Long | 2 | +2.6709 | +2.9586 |
| Opposed / opposed | Short | 15 | -6.5221 | -0.1068 |
| Aligned / aligned | Short | 2 | +0.1379 | +0.7407 |
| Opposed / aligned | Short | 1 | +0.6697 | +0.7798 |

All strata are retained in the JSON. Small postobserved cells are NOT a strategy
trial. Both-opposed longs include winners; old100 aligned trades were also losing.
These results do not justify a universal alignment gate. Recent short dollar losses
are concentrated in larger-risk trades; the earlier short negative-R evidence still
stands. No equal-risk counterfactual, mainnet claim or profitable cure is established.

## Verification and operational boundary

12 local and the same 12 Linux tests PASS (5 committed-reader, 3 extraction, 4 join
semantics). Full Linux/local joined report objects are equal. No Binance requests,
Collector changes, execution/config/service writes, threshold changes or hot deploy.
New43 accounting is frozen canonical data, not newly exchange-requeried settlement;
funding completeness remains unproven. Existing V4 protection is untouched.

Sources:
- `successor_remaining_entry_sources_20261010_v1.json`
  SHA e382e1b7a632e70ccc220f52baad01f3f7dfbde56911a9a9d70e5a7e6b9850bb
- `successor_remaining_signal_origin_20261010_v1.json`
  SHA d2592d4844bc10fa15e3b4f21faa6263d8ce2c6324116ba2d6fd25e966d85723

## Next work, not a completed remedy

Build signal-origin qualification using causal 5m-owned structure/impulse identity,
not transplanted hourly metrics or one more regime veto. Compare all outcomes and
unselected births on identical clocks before any promotion. Quantity planning needs
the operator's risk-budget form/value; the approved 100-USDT ceiling alone is not
a fixed loss budget. Do not silently introduce an arbitrary budget.
Economic remedy OPEN; persistent goal ACTIVE.
