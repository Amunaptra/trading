# TP exchange-link audit — 2026-10-11

## Scope and evidence

All six adverse-outside-MARK TP cases from the unchanged 100-trade cohort
were read through the existing V4 container's Demo credentials. Eighteen
authenticated GETs, zero exchange writes, zero configuration or service changes.
Every original Algo ID/client ID, trigger, quantity, linked actual order,
filled quantity and weighted trade price matched the stored CLOSED owner.
Result: six EXACT_DEMO_LINKED_EXIT; no missing or mismatched cases.

Artifact: `successor_tp_price_basis_exchange_audit_20261011_v2.json`.
Verifier: `tools/audit_successor_tp_price_basis.py`; six local and six NAS tests passed.

| Symbol | Original MARK trigger | Actual MARKET fill | Trigger to order update |
| --- | ---: | ---: | ---: |
| CTSIUSDT short | 0.0341600 | 0.0343400 | 14 ms |
| RAYSOLUSDT long | 2.4605000 | 2.44150000 | 30 ms |
| WIFUSDT short | 0.2146000 | 0.21630000 | 12 ms |
| UNIUSDT short | 7.8120 | 7.8210 | 15 ms |
| ZROUSDT short | 2.2060000 | 2.22910000 | 25 ms |
| AINUSDT long | 0.0504700 | 0.0487000 | 15 ms |

All algos FINISHED; all linked exits reduce-only MARKET and FILLED;
all workingType MARK_PRICE. One authenticated fill per exit.

## Interpretation

These six are not incorrect UI joins, manual exits, or TP submitted only after
the target was reached. The original conditional TP produced the linked MARKET
child. The exchange's recorded trigger-to-update interval is 12–30 ms, which
does not support a seconds/minutes-late application submission explanation.
These timestamps are exchange metadata, not an independent latency measurement.

AIN lost approximately 3.51% and ZRO 1.05% relative to their TP trigger prices.
A MARK trigger is not a guaranteed executable CONTRACT price. Contemporaneous
MARK envelopes and these exact fills establish a payoff-basis mismatch, but
historical contract BBO/depth are absent: basis versus market impact versus venue
simulation cannot be causally separated from this evidence alone.

Current consumer cost arithmetic includes a configured round-trip slippage
allowance; that allowance is an estimate, not an exchange-enforced MARKET exit
bound. Existing cold `successor_exit_execution_v2.target_request` can describe
TAKE_PROFIT GTC limits, but limit conversion is NOT approved by this audit:
triggered-but-unfilled/partial TP, remaining SL and ownership conservation must
be demonstrated first. A limit guarantees neither fill nor realized profit.

This explains lost target payoff in these cases, not the entire stop series.
Prior paired PL-removal and source-invalidation experiments still do not show
a positive entry edge. Economic root remedy remains OPEN.

## Audit runner correction

The first host-side run could not load container-only credentials. Its six
wrapper calls returned locally without authenticated network requests; its
`signed_demo_gets=6` label must NOT be interpreted as six signed exchange reads.
That artifact is retained in staging as an unsuccessful attempt. V2 above ran
inside the existing container and successfully made eighteen signed Demo GETs.
The cold runner now requires credentials before recording request counts.
No credentials were exported, copied or printed.

## Next work

Independently review the existing bounded-limit TP proposal and its Demo
acceptance evidence. Preserve current stops/profit-lock and original cohort.
Do not promote a new financial policy merely because these audit tests pass.
