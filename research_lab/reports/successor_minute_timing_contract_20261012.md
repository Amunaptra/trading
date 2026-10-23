# One minute-timing comparison — frozen before economic replay

Three branches, ALL hour/side arms from the same ten-asset /12-month1m tape:

1. MINUTE: frozen hourly12x5m range and existing geometry thresholds. Process
   closed1m prices: first crossing or current wick-reclaim after that crossing;
   a closed return inside invalidates this hour attempt. Choose first eligible
   minute event, not eventual5m-selected candidates. Stop = latest THREE5m bars
   already complete at that minute. At an exact5m boundary the newly completed
   bar is available. Before that boundary its future low/high MUST NOT be used.
2. WAIT_SAME_STOP: for a valid MINUTE event, wait for its containing5m close.
   Enter only if still beyond the same frozen level and existing geometry
   remains feasible; use the MINUTE event's already-known stop, unchanged.
   Recompute fixed2R price target from the new entry. This controlled delay
   branch is not the legacy policy and may correctly make NO_ENTRY.
3. LEGACY5M: unchanged native first eligible closed5m breakout/reclaim, including
   its original three-completed-bar stop. Same1m-derived5m/hourly inputs and
   same1m follow-up tape. Native float target recorded; price-path2R target
   computed in exact Decimal from price entry/stop to avoid representation-noise
   first-touch artifacts. No exchange tick rounding or executable fill implied.

Same source liquidity10M24h, barrier confirmation/720-hour projection, existing
geometry ceilings/floors, warmup1600closed hours; 1h/4h context not a hard gate.
No new body/RSI/volume/confidence/age threshold or parameter search. Levels and
barriers from context-hour closure; quote volume from SAME minute-derived hours.
The seven original5m OPEN discrepancies remain in data provenance; no mixing of
the original differently opened5m candles with this1m tape.

Follow each entry from the NEXT minute through24h: first SL/TP touch; if neither,
24h close mark. Minute open beyond SL/TP is OPEN_GAP_UNKNOWN (not assumed price
fill); both SL/TP in a minute UNKNOWN. Incomplete horizon without prior resolved
hit remains RIGHT_CENSORED, not zero or a guessed terminal mark. Historical close
availability at+1ms is assumed; no source receipt, BBO/depth/latency/Demo/profitlock
or capacity proof. Gross price basis points minus10bp fixed stress only; no claim
of actual commission/funding or portfolio cash. No-entry is not a winning trade.

Retain every arm and every branch's WAIT/INVALIDATED/GEOMETRY/CENSORED outcome.
Report whole branch, both-sides/months, early-only/legacy-only/paired and
MINUTE-versus-WAIT common-known pairs. No throwing away wicks that do not become
5m entries, no conditioning early entry on later legacy admission. Aggregate event
means/sums are NOT an independent or capacity-constrained portfolio. Previously
inspected history is NOT untouched researcher-independent validation.

Original ROOT/V4/Collector/config/runtime/services/order authority unchanged.
One-symbol-at-a-time cold replay and immutable per-symbol results; no network.
Negative outcome rejects this particular remedy without fitting thresholds;
positive exploratory result still requires fresh forward executable validation.
Source economic cure remains OPEN; this experiment cannot by itself complete it.
