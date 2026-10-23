# Liquidation-Shock OI-Free Pre-Outcome Result V1

Date: 2026-08-31  
Status: `NO_OPPORTUNITY_INSUFFICIENT_SAMPLE`  
Authority: `RESEARCH_ONLY_AUXILIARY_EVENT_STUDY`  
Runtime authority: `NONE`

## Outcome

The OI-free auxiliary Stage-1 build completed over the frozen 1,146-hour
Hyperliquid BTC/ETH source run. Event outcomes remain sealed. The q99
Development sample has 8 eligible merged events against the frozen minimum of
30, so no Development price outcome may be opened and no strategy conclusion
may be made.

This is an insufficient-sample result, not a negative-edge verdict. The q95
robustness sample cannot replace the failed headline gate. Adding OI to this
same interval will classify existing event IDs but will not increase the event
count; a longer independently verified fill interval is required to rerun this
exact auxiliary contract with a chance to pass the sample gate.

## Source and construction evidence

- Logical source hours: 1,146 consecutive hours.
- Logical-owner files: 515.
- Actual owner bytes: 42,759,952,348, exactly matching the frozen metadata.
- Physical block rows read: 52,458,145.
- Selected block rows: 51,879,679.
- Raw fill legs parsed: 359,837,099.
- BTC/ETH block-level economic trade rows: 25,548,937.
- Globally unique BTC/ETH `tid` trades: 25,548,937; no cross-block conflict.
- Unique qualifying long-liquidation legs: 118,239; duplicate identities: 0.
- Fill/source boundary tolerance accepted 1,006 events within the frozen
  2,000 ms tolerance; larger escapes remain fail-closed.

Minute coverage is 68,750/68,760 BTC minutes and 68,749/68,760 ETH minutes.
The longest missing run is three minutes for BTC and two for ETH. These gaps do
not open or synthesize outcomes; any later event outcome requiring missing
coverage must fail its frozen price rule.

## Trigger and sample gate

| Trial | Raw triggers | Merged events | Split/purge eligible |
|---|---:|---:|---:|
| BTC q99 headline | 27 | 12 | 7 |
| ETH q99 headline | 13 | 6 | 5 |
| BTC q95 robustness | 97 | 29 | 21 |
| ETH q95 robustness | 83 | 30 | 18 |

Across the q99 headline set, only 8 eligible events belong to Development.
The remaining eligible events are sealed Validation/Holdout observations.
Development minimum 30 therefore fails.

## Seal and rollback evidence

- Final report payload SHA-256:
  `7ce63f82b82ebcaecc8fbd27cd7da8a55779053af6b3896ddbe9e4b03164d04e`.
- Final report file SHA-256:
  `632636cb4dcc076ec2f186591853e9ef5dea67661d3db23381070313ffe1391e`.
- Unique-trade minute artifact SHA-256:
  `c2c09144de1685945a9efdc992d5f479e35f9347e2450e36bec3c6e70d29f571`.
- Liquidation-bin artifact SHA-256:
  `533efbd02645adb798be8695825fcfc0aa5063bff93a344d5eb0e5fdbfc457a2`.
- Pre-outcome event artifact SHA-256:
  `2412b2992e211041b302738d42666ea04cc00ecf209841ff90377490380f8dc7`.
- Staging trade SHA-256:
  `8afc5e2b0b3b27bd6f40ed3f68a6bc4ac256bb480b4598637c245a9c05b6801c`.
- Staging liquidation SHA-256:
  `e3223b595d7d7d890e0c8a08f20c0a59e8c0c6d2f42e4d415d25963ef82e74c6`.
- Server tests: 9/9 passed with pinned PyArrow/DuckDB.

Claude independently identified the live-byte and staging-hash proof gaps;
both were corrected before the final seal. The first production attempt also
failed closed on a 13 ms hour-boundary skew. The implementation was aligned to
the already frozen 2-second source tolerance and the failed artifacts were
retained separately.

Collector, V4, exchange, capital, raw files and the original OI-conditioned
contract were unchanged. Rollback removes only the auxiliary contract, code,
venv and research artifacts.

Signature: LIQUIDATION_SHOCK_OI_FREE_PREOUTCOME_NO_OPPORTUNITY_INSUFFICIENT_SAMPLE
