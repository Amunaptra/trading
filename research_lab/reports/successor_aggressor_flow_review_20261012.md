# 5m participation ownership and cold preservation — 2026-10-12

The original all2286 OI-control packet is published and verified on `.197`.
OI sign is not qualified as an entry gate. Two data-loss points are reproduced:

1. `public_5m_feed_v2` drops REST columns 7/8/9/10 and WS q/n/V/Q. A full-payload
   source_ref hash cannot recover discarded quote/taker/trade-count fields.
2. `entry_admission_v2._bounded_row` drops these extras again before work items.

Shared canonical capture retains taker fields for **1h only**; its normalizer
enforces 1h boundaries. The six saved causal 5m receipt sets retain no taker/quote
fields. Neither hourly data nor historical downloads may be backdated into 5m
receipt evidence. Missing is not zero. This gap is NOT a proven cause of losses.

## Cold implementation

`aggressor_flow_v1.py` preserves bounded exact Decimal totals/taker buy/sell in
base and quote units, quote delta and trade count. Sell is total minus taker buy,
not new short positions or resting liquidity. `public_5m_flow_adapter_v1.py`
wraps existing REST/closed-WS normalization; legacy price projection, schema,
reference and clocks are unchanged. No IO, extra subscription or order authority.
No flow/price/side threshold added.

MISSING / INVALID / NO_RECORDED_TRADES / CONFLICT / OK are separate. Later complete
observations are visible only at their own receipt clock; conflicts become unknown
when the second disagreeing observation becomes visible. Numeric representations
such as 6 and 6.0 agree. Malformed flow does not veto valid legacy price evidence.

## Verification and boundary

17 distinct tests PASS on Windows and NAS staging. ALL parsed proof fields match
exactly, including synthetic fixture evidence and source hashes. Tests cover full
REST, legacy 7-field REST, combined/raw WS, open event, invalid counts/units,
future observation, late completion, conflict, decimal equivalents and tampering.
These are **synthetic protocol fixtures**, not actual live payload replay, an
economic trial, full coverage-worker regression or a deployed flow feed.

Cache-loss test explicitly proves that promoting only the wrapper is insufficient.
Live native SHA c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224;
live adapter SHA 05e80004e7b9f074f939a65d7486bd4bd0a771828b18357259b44e213284f63a.
No live producer/cache, Collector, V4, config, services or exchange changed.
Cold pack/reports and backed-up top-section ops-document merge only.

## Next implementation

Existing feed owner -> adapter -> separately bounded causal observation state ->
entry archive, without changing first price receipt, TTL or price evidence IDs.
Test duplicate/REST repair/reconnect/work-item behavior before observational runtime
promotion. Existing messages only, no second poller. Then qualify a distinct joint
price/participation/positioning mechanism with original eligible/waiting population,
unknowns retained, same clocks, risk geometry/costs and chronological unseen outcomes.
Do not add a flow/OI gate or retune rejected ridge models. Economic cure remains OPEN.

Rollback: opt-in modules are not imported by the live worker, so no runtime revert
is needed. Retain immutable cold packet; only revert backed-up ops documents if
their merge is unwanted. Never reset the workspace or delete original evidence.
