# New NXPC stop and recovered recorder error — 19 October 2026

Heartbeat01:11UTC; frozen01:12:16UTC (04:12:16Europe/Bucharest).
No exchange requests, production changes, restart, entry disable or threshold
search. Original18–25October entry window/report26OctoberUTC unchanged.

## New NXPC short: failed continuation, owned original SL, not exit overshoot

Candidate285bac42adffb5c6ae6a4b2ec7bf28338a201c1cb4ac2b8d3bb78f22767b96f1,
plan1d806313f9512456ca0ec4812f38f87f5cb799f54237dfd9f4cdda07cb0c73d2.
Original source00:19:59.999UTC: CLOSED_5M_BREAKOUT short, firstcross.1585 below
frozen.1586, original stop.1605,target.1545. Native predicates, version pins and
source-before-order clocks reproduce. Hour context RANGING/NEUTRAL confidence
.06145 is context, not a veto; this is not an implementation-side inversion.
This native pattern is an hour-range cross, not verified impulse birth.

Entry171165712 SELL623units/.1585 at00:20:09.832UTC, exact source reference;
9.833s source-close-to-fill, quote708ms at claim/968ms at fill inside2s validity.
OriginalSL1000000246143322/clientv4stop_NXPCUSDT_1d806313f951/.1605,
TP1000000246143324/.1545, bothfull623/reduceOnly/MARK_PRICE. Created1.457s and
1.761s afterentry: not atomic, but no omitted/missing protective placement shown.

SL FINISHED/actualTypeMARKET, child171170698 BUY623/.1605 at00:31:04.083UTC.
Trigger00:31:04.082UTC:1ms timestamp delta. Local observation53.956s after trigger
is not execution delay. TP canceled without fill. Signed entryquote98.7455 and
exitquote99.9915 conserve quantity/cash. Stop reference-1.246 plusfilldifference0
minusfees.09936850 =net-1.34536850USDT excluding separately reconciled funding.
No adverse exit fill relative to original stop, and no missed original target.

Sampled mark peak-.1R: no observed profitable excursion, NOT a proof that no
positive tick ever existed. First pre-exit Public5mclose00:24:59.999/.1596 is back
inside frozenbase.1586; next00:29:59.999/.1598 remains inside, both before stop.
Publiccloses are not DemoMark nor executable fills. Original rule generated the
short as designed, then observed continuation failed. Do not fit a new regime/
base-reentry gate or claim a unique economic cure: previous winning counterexamples
remain retained. No hypothetical earlier-close cash was invented.

Original source22,730,149bytes and Publicpath22,736,843bytes scanned once, each
under existing32MiB per-owner bound; no full history/index replay. Packet
successor_nxpc_stop_20261019_v1 contains exact source/path/cash analyses. Two local
tests verify source/cash/identity and the delta classification below. Not a profit
test. No need to rescan the old AVA or these NXPC archives next heartbeat.

## Preserve winners and distinguish canonical closure from owner finalization

Five reservations newly became CLOSED: OGN+1.09811338,Q+1.50331394,
BOME+.48006654,ALT+2.11405716,NXPC-1.34536850. All signed cash/quantity/owned
exit identities checked; combined net3.85018252,fees.47667388,gross4.32685640.
However ALT's canonical close at00:12:32.071 was already present in the PREVIOUS
00:13 capture while reservation state remainedFILLED (no owned exit yet recorded).
It is a newly finalized owner, NOT a new canonical financial close this interval.
Actual newly observed canonical four cash sum1.73612536 equals DBnet movement.
Do not double count ALT, call every owner-state transition a new exchange close,
or silently assign it zero because ownership confirmation lagged. This was not
established as a software defect; the cold analysis now explicitly separates the
two denominators (analysis_v2 preserves originalv1).

Current66CLOSED/4FILLED/7EXPIRED_UNSENT/1ZERO_FILL/1ACCOUNT_RESET_UNRESOLVED.
All previous61closes retained by reference; no old CLOSED payload reread.
Open/unknowns are not final zero cash. Natural winners and technical/manual
incidents remain unchanged. No aggregate success/causal recorder-effect claim.

## Separate reproducible observability defect: recovered error loses its cause

Live actual consumerPID1326408/epoch1792359975687, fresh232ms, ACTIVE_DEMO/ordersON.
Recorder is writing:1,884,538records, queue1,34watched, currenterrorNULL but
cumulativewriter_errors=1. Last heartbeat had zero. This proves one recorded
error and current recovery, NOT the error's actual root cause or zero data loss.
No queue-drop counter is recorded, but offers skipped during temporary watch
clear cannot be quantified from this status. Treat coverage as uncertain.

Observed installed implementation clears self.error on recovery; status lacks
last_error/last_error_at_ms, and the catch path stores no durable error event.
Reproduced in the ACTUAL Linux image using only a temporary fixture: inject one
OSError:SYNTHETIC_TRANSIENT_READ_FAILURE, allow recovery, verify lateststatus
errorNULL/writer_errors1 and no retained past reason. Script
tools/reproduce_evidence_error_history_20261019.py changes NO production file,
ledger, setting or socket. The injected OSError is NOT claimed to be the cause
of the actual production error. Its cause remains UNKNOWN.

Recommended narrow change, NOT implemented: persist last-error type/detail/local
timestamp, recovery timestamp and coverage-gap interval/unknown-count marker in
recording health, even after current error clears; retain a bounded audit event
when storage permits. Preserve explicit gap evidence when storage itself fails.
Do not add any trading gate, new Binance request, order change or restart solely
to diagnose this. Explicit user approval is required before production repair.
This is a recorder diagnosis defect, not evidence of an execution-engine fault.

## Next boundary

heartbeat_20261019T0111_v1.json SHA
cb1518623806f87eb7f41b2421415713a03453f35a10db5c11b570dff9f12750.
Use --previous and this digest in the bounded audit-amended reader. Current
source/financial pins and original seal match approved deployment. No production
patch applied. Goal incomplete; pending recorder error-history approval and
continued independent outcome evidence, not threshold rescue.
