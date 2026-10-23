# Original28 decisions: exact rule, unproved economic selection

2026-10-16. Research-only continuation of the frozen547/28cash diagnosis.
Live host192.168.100.197:/mnt/SlotEng/Project/trading. No motor, V4, settings,
Collector, service, order or risk-policy changes. Economic-remedy goal OPEN.

## Finding

Recovered ALL28 original decision events and their672 archived closed-bar
receipts, including16stops,7profit-locks and5TPs. Independently reconstructed
the12bar frozen base, first closed cross, current reclaim,3bar stop and fixed
2R target. All28 match the stored native rule exactly. Original immutable
source/owner/cash identity, intent stop/target, submission deadline and terminal
entry-side/quantity semantics also match. This is not a full economic validation,
full current1h/4h context reconstruction or authenticated exchange requery.

The observed implementation faithfully executes its price-geometric rule. That
does not make the rule a predictive economic advantage. This fresh sample does
not expose a coding omission that would repair losses by adding candle color,
flow direction, a different trigger price or another automatic rejection.

| Original outcomes | n | Direct breakout | Retest/reclaim | Favorable signal body | Aligned last3bar quote flow |
|---|---:|---:|---:|---:|---:|
| Stop |16|14|2|16|15|
| Profit lock |7|7|0|7|6|
| TP |5|5|0|5|5|

Flow is known in all28. These are descriptive outcome groups, not prospective
filter performance or proof that flow has no value in any other strategy.
All28 signal bodies favor their proposed direction; candle-color checks would
not remove these16stops. A simple positive3bar-flow check also passes15stops.
Do not fit a magnitude threshold after seeing this table. Both reclaim entries
lost here, but2selected cases do NOT qualify a reclaim-route ban.

## AGT: what the actual decision meant

Candidate0ad49d9bf9472b748b3f0f9311ed85d01b1a77462f38f6a3083466b34344eda5.

1. Original1h base closed08:59:59.999UTC. Native frozen long level0.039872.
2. Native first closed cross occurred09:29:59.999UTC. The09:39:59.999UTC
   signal is2bars later, not a newly born first-breakout signal.
3. Signal5m candle opened0.039944,low0.039610,high0.040193,closed0.040121.
   Low retested the frozen level; close reclaimed it with a positive body.
   Thus the implemented route is CLOSED_5M_RETEST_RECLAIM.
4. Source as-of09:40:00.525UTC and recorded09:40:00.528UTC; final closed
   receipt arrived09:40:00.520UTC. No future receipt used in these24bars.
5. Source stop0.039486 and source target0.04139099999999999 exactly match
   the independent three-bar stop /2R calculation. The signal close is0.040121;
   emitted plan entry_reference0.040119 is the joined book entry-VWAP reference,
   not an assertion that the original candle close had that price. Current
   signal_plan_v2.py explicitly copies geometry.entry_vwap. Fixed stop/target
   are unchanged. Do not mislabel this2tick reference difference a source bug.
6. Prepared09:40:02.632UTC, submitted09:40:07.850UTC, filled09:40:08.156UTC;
   submission is inside the original15second deadline. Execution latency is
   recorded, not assumed to explain the subsequent reversal.

On the EXISTING two-turn diagnostic convention, the visible active leg began
at low0.036905,12five-minute bars before the signal. The original source close
is+8.71427% from that origin, with a visible earlier peak0.040700. Its local
frozen-level displacement is only+0.62450% (0.39213R by its source stop).
This demonstrates the distinction between local level proximity and physical
move age. Two-turn origin is a diagnostic convention, not unique ground truth;
history before the retained24bar prefix is unknown. It is NOT a new entry gate.

Original context says UP/TRENDING,confidence0.92758,ADX1h40.6029; 4h component
aligned. Last3bar directional signed-quote fraction+0.0379223. Consequently,
"weak regime", "negative body" or "opposing3bar aggressive flow" is not an
accurate explanation of this particular decision. Context fields here are the
original stored inputs, not a full reconstructed context pipeline.

The market then reversed: the previous report's retained Demo1m Mark AND
contract bars both cross below the stop in that minute. The owned stop child
exits at0.039682, better than0.039486, after8.915seconds. Minute bars cannot
resolve the exact within-minute trigger sequence. Do not claim no timing risk
or a fully authenticated trigger audit from this evidence.

## Why a blanket late-move rule is not a root repair

The same frozen cohort includes ZEREBRO's profit-lock closure with a visible
two-turn origin-to-source move+10.52198%, and AGT's earlier profit-lock closure
around+8.01311%. Hence "already up8%" does not separate all losses and winners.
The sample is selected by closure membership, origin history is partly unknown,
and observations are dependent. These examples refute a universal explanation,
not establish a profitable exception, threshold or side/route policy.

The root-level deficiency supported by the accumulated evidence is that a
recognized breakout/reclaim plus attractive target geometry was used without
demonstrated durable net advantage for its actual managed payoff. Correct code,
positive momentum/flow and strong context are compatible with failed economic
selection. This is not proof of impossibility, nor a claim that every individual
stop could have been predicted. A profitable replacement has NOT been proved.

No new filter, source variant, risk/stop widening, profit-lock retuning or order
permission change is justified by this audit. Do not repeat original28 source
recovery or the same body/flow/age checks as new progress. Further replacement
work needs a distinct economic premise and independent evidence; a future
trade's outcome must never become its selector.

## Source recovery and verification

Reuse the committed segmented entry_v2_coverage lake. Hash-check durable head,
original event bodies and compressed archives; retain exact byte pointers.
Positive locator read191,264,741bytes, found18/28. Resumed only unresolved
segments,469,745,087bytes, revalidated all18pointers and found remaining10.
Total body reads661,009,828bytes, not a full historical rescan. Exact28pointers
are reusable. No endpoint monotonicity, full chain/genesis or absence proof.

Initial cold audit import missed the existing inert research overlay; it failed
before analysis. Adding the explicit cold package path resolved it. No live
research module was installed. Tests:7new cohort/identity/expired-window/order/
rehashed-wrong-target checks plus5existing source-kernel regressions pass on
Windows and NAS (12each). Full parsed local/NAS audit matches, all28rows and
aggregates. Tests prove inspected contracts, not market success.

Inputs:

- Frozen snapshot9ca0edc48ad51d0bddf0d6fa04e3b9520b78bc47aee80347721664692d5977be.
- Cash reviewdc3ae04117986745620fe2c5604787e0146c329b2c549f51f2cd5e2e6b729c00.
- Complete sourcec97191079c506ea7746162b74cf0ba6b60d84791e0febd2a56d46a15f4e4f3c6.
- Policy5567657975b32079730088fe1fa197fbf97dc74dbddfcf65c546d59c75a8362c.

Tools:capture_successor_fresh28_sources.py,analyze_successor_fresh28_sources.py,
test_successor_fresh28_sources.py and existing pinned cold validators.
Cold pack:data_lake/research/successor_original28_sources_20261016_v1.
Rollback discards cold diagnostics/restores backed-up ops sections; there is
no financial/service deployment to reverse. Previous cash/probe pack retained.

<!-- OPS_HANDOFF_BEGIN -->
## 2026-10-16 — Original28 recovered; correct rule is not economic qualification

Read research_lab/reports/successor_original28_decisions_review_20261016.md.
All28 originalevents/672receipts recovered; independent12barcross/reclaim/
3barstop/2Rtarget+intent/submit/entry contracts exact.16SL14direct+2reclaim;
all16favorable bodies,15/16positive3barflow. AGT8.915secstop isreclaim2barsafter
nativecross;visibleleg+8.714%,locallevel+.6245%,UPconfidence.9276. Notnewimpulse.
YetZEREBRO+10.52%/earlierAGT+8.01%won: no blanketage/flow/route/regimeveto.
12tests/host/fullparsedparity. Exactpointers retained;661MBbodyreads,noAPI.
Pack:data_lake/research/successor_original28_sources_20261016_v1.
DoNOTrepeatthisaudit/body/flow/agevariantsasnewprogress. Independent economic
source remedy still unproved; no live motor/V4/config/Collector/orderchange.
<!-- OPS_HANDOFF_END -->

<!-- OPS_CHANGELOG_BEGIN -->
## 2026-10-16 — Frozen28 original decision and order contract recovery completed

Newcoldtargetedlocator/resume+audit/testoverlay recoversall28events/672original
receipts;18positivepointersreused,remaining10targeted.661009828totalbodybytes,
zeroAPI. Independentpricekernel/intent/submission checks exact;12tests/host/
fullparsedlocalNASparity. AGTlatevisibleleg/reclaimexplainedwithoutposthocgate;
allstopsfavorablebodyand15positiveflow preclude simpleomissionstory.
Report successor_original28_decisions_review_20261016.md;immutablecoldpack
successor_original28_sources_20261016_v1 andbacked-upopsnotes. No live source/
settings/V4/Collector/services/financialchange. EconomicgoalOPEN,notfixed.
<!-- OPS_CHANGELOG_END -->
