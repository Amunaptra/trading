# First natural entry after approved wallet-reset reconciliation

## 18:37 UTC follow-up — third entry, still no new close

New RSRUSDT short candidate
`8cef26a1c789cfca093f3f2e94718889a703d3462a70e005956682e6ee73f5c9`.
Entry351367396 at18:35:12.971UTC,53022qty/.001869,99.098118USDT notional,
isolated20x. SavedinitialSLAlgo1000000245811716/.001886 and
TPAlgo1000000245811719/.001838 matchfullquantity/side and attemptPROTECTED_OPEN.
Existing puregeometry checker validates only this new owner; initialtrigger
risk.901374USDT <=reserved1.06044; ratio1.8235294118 beforefees, notexpectancy.
Quoteage atentry1105ms, originalquote/submit/entrydeadline checks pass;
sourceclose-to-entry12972ms, not itself proof of a causal latency loss.
Sourceevidence b7ee20bf04faf1d1f0a1d369ade7a6a6a0abe6b6050d776c75d1aa2131d33a57.
Outcome/net/eligibility remain pending, not zero or excluded.

Capture walletresetpacket/goal_followup_20261018T1837_v1.json,
SHAe567405161945aa681f1d4c8f1437cdd95990ea2802121ab5556801cc24a485b;
delta1837 vs1832 has zeroNEWclosed.50owners=41CLOSED/3FILLED/4EXPIRED_UNSENT/
1TERMINAL_ZERO_FILL/1ACCOUNT_RESET_UNRESOLVED. ActualsamePID1264621 live, fresh
ACTIVE/ordersON, source/financialpins/canonicalparity verified. STRK/S remainopen.
No production/config/order/restart/API/rawarchive changes. EconomicgoalOPEN.

## 18:21 UTC follow-up — second entry, no new close

New SUSDT short candidate
`6e1e7c6e372a3c4d13364852e3a348c9d903f28803770b5ff95ca5404c772afa`.
Entry241747386 at18:20:12.739UTC,1923qty/.0513,98.6499USDT notional.
Saved verified initial stopAlgo1000000245793565/.0519 and
targetAlgo1000000245793573/.0502, BUY/reduceOnly/MARK_PRICE/NEW, both1923qty.
Matching plan7c1cc354ae373233a8e90f431d802ee1f6f10890b0f195f6e7948c4fec608360
and attempt PROTECTED_OPEN. Pure existing geometry checker validates ONLY this
new record: ratio1.8333333333 beforefees, initial trigger risk1.1538USDT under
reserved1.56156146391890265. Source-plan ratio already1.8169640463 beforefill.
No net/outcome/evaluation conclusion while open. STRK remains FILLED.

Transport was explicitly DEMO_REST_FRESH_RECOVERY because
demo_stream_fresh_post_plan_quote_unavailable; do NOT describe this as an
uninterrupted WebSocket path. Fresh original quote clock and source expiry
checks pass; fallback occurrence alone is not proof it caused a trading loss.
Sourceclose-to-entry12740ms; initialstop/TPcreation1321/1632ms afterfill.
No new API request was made by this audit: these are stored execution receipts.

Input walletresetpacket/goal_followup_20261018T1821_v1.json,
SHA50d3968de7c8b62c4412830caa7d25328bbbb91a1a58b4cfb6efe8dfc6ae6a64;
delta_20261018T1821_v1.json versus18:11 records zeroNEWclosed.
SameactualPID1264621 live, sameepoch, ACTIVE_DEMO/ordersON,47owners=
41CLOSED/2FILLED/3EXPIRED_UNSENT/1ACCOUNT_RESET_UNRESOLVED. No code/config/
order/restart/threshold/archive replay change. Preserve both opens and ZKunknown.
This updates the next delta boundary, not the sealed economic cohort.

## Observed event — still open, not an economic result

STRKUSDT short entered at 2026-10-18 18:10:07.020 UTC (21:10 local).
Candidate `47a20d33b07bbc34198a49cbd0ec21c959815a29902db39539ee1b8bd34cb905`.
This is neither earlier STRK stop `da39b85d8e...` nor earlier profit lock
`86c91a2b6b...`. Do not merge by symbol or call a profitable/failed result yet.

Frozen 18:11:54.632013 UTC capture:
`data_lake/research/successor_wallet_reset_20261018_v1/goal_followup_20261018T1811_v1.json`.
SHA256 `84ffdd7529927d2b2bd66f7b66a1e456502b283620e24dbc6a819e09fdaad7be`.
Only one new reservation vs18:06capture; no new close. Manager PID1264621
observed live, same epoch1792325588578, ACTIVE_DEMO/ordersON. Snapshot freshness,
canonical parity and financial/source pins verified by existing bounded reader.
Owners46=41CLOSED/1FILLED/3EXPIRED_UNSENT/1ACCOUNT_RESET_UNRESOLVED.

## Exact stored entry/protection evidence

- Plan `8e6e4455dc76a6fd5df4b7a51a103f27be8ea6f65e1b07dfa6d63fcfb8b91253`.
- Original source evidence `2b4938734bf6c89632951fbd231b099a37817d0e17e9545148878439df6bc378`.
- Entry305469809, client`csv2_47a20d33b07bbc34198a49cbd0ec21`, filled1667.7
  at.05940000, executedquote99.06138000 USDT, isolated20x reservation.
- Original source stop.05996/target.058309999999999994 retained by binding.
- Recorded exchange initial SL.0599, STOP_MARKET BUY reduceOnly1667.7,
  Algo1000000245781746, client`v4stop_STRKUSDT_8e6e4455dc76`.
- Recorded exchange initial TP.0584, TAKE_PROFIT_MARKET BUY reduceOnly1667.7,
  Algo1000000245781767, client`v4tp1_STRKUSDT_8e6e4455dc76`.
- Both saved exchange legs NEW/MARK_PRICE; attempt PROTECTED_OPEN with matching
  candidate, plan and entryorder. This is retained authenticated execution-path
  evidence, not a new signed query or a guarantee they remain open afterward.

No exit yet; net and evaluation outcome remain pending. Do not mark this entry
excluded merely because it is open. Geometry reader's pending eligibility field
now returns null instead of false; no strategy/evaluation/runtime rule changed.
The older geometry v1 file is retained, not overwritten; current recomputation
and tests clarify this nullable diagnostic field.

## Original clocks and geometry

Source close18:09:59.999, entry18:10:07.020:7021ms. Original Demo quote age at
claim1122ms and exchange entry1575ms, within recorded2000ms original validity.
Claim-to-entry453ms. These are separate clocks, not synchronized causal latency.
SLcreation2715ms and TPcreation3895ms after entry. Bracket establishment was
not atomic with entry; do not claim zero unprotected interval. No evidence in
this packet of a lost leg, emergency close, or geometry mutation.

Plan reference.05942493999526181; actual entry adverse difference.0466115857
sourceR. Source-plan ratio2.0837662793; entry-only fixed-source ratio1.9464285714;
initial exchange bracket ratio2. Initial stop-trigger cash risk.83385000USDT,
reservedmax1.11539946237734932875. Target-trigger grossdistance1.66770000USDT.
These are price distances before commissions/funding and market-fill differences,
not predicted profit or guaranteed maximum loss.

## Verification and next action

Existing pure geometry checker ran ONLY on the new candidate, not another replay
of the previous41 closes. Source plan digest, matching binding/candidate/source,
actual executedcash, IOCprice/quantity/bound, exact initialleg sides/quantities,
original quoteclaim/entry lifetime and attempt PROTECTED_OPEN identities checked.
Original input retained for reproduction; no original candle archive read.
19 combined cold regression tests pass, including unknown eligibility null.

Next bounded close comparison must include this candidate and conserved exits,
terminal trigger/child identities, sourceplan, cash and fees. Keep earlier41
closed records and reset ZK unknown; current display clean epoch unchanged.
No exchange request, order/config/hotcode change, restart or threshold adjustment.
This confirms natural entry after reset repair, not economic goal completion.
