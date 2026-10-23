# One fixed-price entry thesis, not a live limit-order conversion

Use all 2,286 original pattern controls and their already pinned 120m OHLC cache.
No archive scan or Binance request. Preserve every original signal, side, stop,
target and baseline original risk denominator. Change only hypothetical entry
price to its frozen breakout level; quantity is conceptually held fixed, not
reallocated to 100USDT or equal risk. No new stop/target/side/threshold search.

Pending lifetime is EXPLICITLY a different hypothetical policy: cancel at original
hourly context decision+12*5m, not the current 15-second signal-plan deadline.
This cannot be described as a compatible execution fix or deployed under V2 plans.
Signals with no remaining pending window stay in the denominator as unavailable.
Price-path end stays original signal+120m for BOTH branches, not reset at touch.
No-touch after hypothetical entry is not zero, and 120m is not a liquidation rule.

Earliest contact with limit is only price-touch eligibility, not a real maker fill.
No queue, latency, quote, Demo/public basis, partial quantity or cancel-race proof.
If a contact occurs in the first partially pre-decision bar, retain UNKNOWN and
do not pretend the order was still unfilled later. Contact in expiry boundary bar,
opening through limit, or entry and SL/TP in the same bar retain ordering unknown.
Do not invent favorable intrabar sequencing. After a known touch-eligible bar,
later SL/TP dual touch or opening gap remains unknown. Missing/conflicting OHLC
remains unknown, including after no-entry scans; do not select complete winners.

Report all controls by original source state, side and route. Also retain exact
original170 identity subset as a descriptive bridge, not a new strategy cohort.
Baseline existing paths must replay exactly. Compare only common-resolved
price paths with original-risk units, keeping excluded states/counts explicit.
Neither resolved means nor hypothetical contact counts qualify economic edge.

Same tests local/NAS, complete output byte equality; no economic promotion.
If path evidence is promising, actual conditional fills, opportunity costs,
fees, financing, capacity and untouched prospective evidence remain necessary.
No limit-order/V4/Collector/service/config/runtime/financial changes. Goal ACTIVE.
