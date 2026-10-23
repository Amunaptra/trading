# Repeat BR incident — first repair was incomplete

Authority192.168.100.197 /mnt/SlotEng/Project/trading. Demo only. Source64,
strategy,15s TTL,10positions/100notional/5–20x limits and Collector unchanged.

## Failure and actual safety recovery

BR long entry312460812, csv2_f0943976f69ab37c55c95bd8ae20ca,
07:50:11.427local,222qty. Three authenticated fills:19+13 at0.44486 and190
at0.44487. Cumulative quote98.76082, actual VWAP0.44486855855855856.
Order avgPrice summary0.4448686. The prior1e-12 relative representation tolerance
was inadequate for rounded multi-fill means; canonical intent/protection never
registered, emergency ownership also blocked. Auto-paused successor entries.

Explicit activation pause08:52local. Original stop0.43113 already breached,
so an old stop would be inappropriate. After exact order/trade identity and
totals verification, recorded original owned intent, closed222 by reduceOnly
MARKET SELL sv2exit_312460812/order312491107. FILLED08:54:41.559local,
avg0.42322; authenticated position flat, reservation CLOSED. Unprotected gap
~64min. UI canonical closed record net-4.90233782: an execution defect loss,
NOT a protected strategy stop or safe end-to-end result.

## Correct ownership contract

Keep exact symbol/side/BOTH/signed qty/client/order identity. Compare position
entry to signed order cumQuote/executedQty, not its rounded average summary.
Validate that precise mean rounds consistently with avgPrice precision before
accepting it; position representation tolerance remains1e-12. No blanket bigger
price band and no extra hot-path trade requests. Actual trade GET used only
for incident corroboration. Existing canonical summary price remains compatible.

## Missing protection transport step

Original BR target0.47087999999999997 would have invalid transport precision;
new gateway skipped the established protective price-grid adaptation. This was
found during replay, not claimed as a confirmed exchange rejection for BR.
Cache current Demo tick from existing prerequisites (no extra initial entry
GET); recovery after restart loads exchangeInfo once. Remove tiny float noise
by nearest-grid snap; actual sub-tick values round conservatively with existing
V4 round_price: long SLup/TPdown, short SLdown/TPup. Original source plan/hash
unchanged and never compute a new target from fill. Emitted actual BR target
0.47088, not0.47087 from naively flooring float noise.

Consumer now stops the same pending batch immediately after an unknown or
unprotected entry; earlier check only stopped the following cycle. This closes
a safety gap without adding a strategy gate or serial single-position limit.

## Verification

61Linux successor tests PASS. Actual VELVET short and BR multi-fill long records
replayed using isolated ledger and REAL dispatcher/protection builder. Transport
simulated, enforces tick modulo and repeats with only one intent/two legs/no
entry resubmit. Replay proves code path; not real exchange network behavior.

Real controlled BR short at09:05local, same Consumer/dispatcher/shared lock:

| Stage | Actual exchange evidence |
|---|---|
| Entry |312494310 FILLED,233 @0.42329,98.62657USDT,isolated20x|
| Stop |1000000229561172,BUY233,0.42753,reduceOnly/MARK_PRICE/NEW|
| TP |1000000229561180,BUY233,0.41482,reduceOnly/MARK_PRICE/NEW|
| Close |312494333 FILLED,BUY233,reduceOnly MARKET|
| Cleanup |Authenticated flat, own Algo legs absent, ledger CLOSED|

Test original target included intentional float noise0.41482000000000001;
exchange accepted normalized0.41482. Fresh real5m close +15s retained, no old
natural plan retimed. Explicit successor_v2_demo_smoke synthetic cohort; NO
strategy/PnL edge claim. Natural activation was OFF throughout test.

Only exact consumer child refreshed; manager/source/Collector/other Apps NOT
restarted. finish_successor_br_incident.py requires exact test entry+exit FILLED,
account flat, no active reservations and no BR Algo orders before restoring
unchanged Demo activation. Final JSON records actual activation time. A future
NATURAL auto-protection/closure is still a distinct acceptance observation.

## Files / reports / rollback

Changed ownership helper successor_v4_intent_v2.py, successor_demo_gateway_v2.py,
successor_demo_consumer_v2.py and matching tests. Scoped tools: inspect active
incident, repair BR exact owned closure, replay real fills, controlled test,
finish activation. No secrets in evidence or logs.

Backup backups/successor_velvet_incident_20261005T055208Z contains preimages;
consumer saved before its edit. Ledger backup is evidence ONLY; never restore
over new reservations/closure. If regression disable entries FIRST, preserve
exchange legs and ledger, restore module preimages only knowingly (old code
reintroduces this incident), then refresh exact child. No bulk rollback/reset.

Reports: successor_br_incident_recovery.json, successor_actual_fill_replay.json,
successor_br_controlled_protection_test.json, successor_br_incident_final.json.
Final Demo restored enabled_at_ms1791180466950, ACTIVE_DEMO rechecked09:09local,
no active reservation/account position. Local/live module SHA256 match.
.61 Nomic publication/index is pending: SSH100.93.53.38 timed out; do NOT
interpret old semantic memory as confirmation of this second repair.
Live operation: python3 -m tools.repair_successor_br_incident (already closed,
do NOT rerun to make new exits); replay is read-only against live exchange.
