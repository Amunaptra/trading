# Demo price evidence recording LIVE — 19 October 2026 local

User explicitly approved evidence retention, not financial tuning.
Deployment18October21:46:10UTC /19October00:46:10Europe/Bucharest.
Authority TrueNAS192.168.100.197, /mnt/SlotEng/Project/trading.

## Delivered and verified

Existing received Demo bookTicker events are now retained in a bounded research
journal. Existing Mark projections are also sampled with their original source
publication timestamp; they are NOT complete Mark ticks. No new REST operation,
websocket endpoint/subscription/symbol or recorder-specific Binance request.
Normal trading transport and reload reconciliation still operate; do not read
"zero extra recorder requests" as "no ordinary Binance activity at all."

Changed existing files:
- execution_layer_v4/src/successor_demo_quotes_v2.py: fail-isolated raw-observation
  enqueue hook, per-connection generation, health. Price selection/validation and
  subscription methods unchanged; never rewrites cached quote timestamps.
- execution_layer_v4/successor_demo_gateway_v2.py: starts explicitly enabled
  evidence worker; financial gateway methods AST-identical.

Added:
- execution_layer_v4/src/demo_price_evidence_v1.py: bounded nonblocking queue,
  one existing-process worker, RO ledger/Mark projections, append-only segments.
- execution_layer_v4/config/demo_price_evidence_v1.json: recording resources only.

Output host path: /mnt/SlotEng/Project/trading/data_lake/research/demo_price_evidence_v1/.
Current run fc56b93a1814403aaaef5bfdd081be0f. Schema DemoPriceEvidenceV1;
run UUID/sequence, exact owner candidates, raw exchange E/T/update id, bid/ask and
displayed quantities, local wall/monotonic receipt time. Raw observations may
include stale/rejected events and are explicitly NOT attested decision quotes.
Ownership manifests prioritize active proven entries; closed owners watched24h,
maximum256owners, omissions explicit. No order or private auth credential retained.

## Concrete live proof, not just compilation

62 staged tests passed in the actual manager image,0failures/0errors/0skips,
socket.connect blocked. Includes actual Linux worker/flock/journal fixture,
queue full, broken recorder isolation, ownership horizons, sampled Mark clocks,
transient failure recovery, and existing quote/protection/consumer/management tests.
Local Windows subset28passed/1Linux-onlyskip before final recovery test; latest
recorder-only12passed/1Linux-onlyskip. Actual Linux62 has NO skips.

Publish command: sudo python3 /tmp/demo_price_evidence_20261019/deploy.py.
Same V4 writerflock held; fresh existing private snapshot plus all7exactowned
FILLEDpositions and both protection types verified, no pending/unknown write.
Only consumer process1264621 ->1326408, new epoch1792359975687; manager supervisor,
App/container/server not restarted. No forced trade or extra exposure probe.

At21:47:12UTC, actual process1326408 exists; fresh ACTIVE_DEMO/ordersON. Existing
16sockets/456symbols connected, recording29watched symbols. Status: offered8233,
written8269including manifests/marks, queue0, errorsNULL, drops0, omittedowners0.
Complete first130927journal bytes verified:201records=1manifest+14sampledMarks+
186rawbooks; prefixSHAa1a4a1159f4ffac22aceaaaa971357d378fff39bdbb9741ffaba0578b93de4ba.
Existing private snapshot21:47:07UTC still matches exact same7quantities/SLTPids.
No signed fresh exchange check beyond normal producer reads is claimed.

Proof packet successor_risk_exit_math_20261019_v1/evidence_deployment.json and
evidence_live_proof.json. Full installed SHA and original preimage pins are in
the deployment receipt; code/test bytes match. Settings, activation, evaluation
and original prospective seal hashes unchanged. Gateway/quote FILE hashes did
change for approved evidence hooks: this is a declared audit-only amendment, not
a claim that every pre-seal binary is byte-identical. No financial-study reseal,
outcome reset, deleted winners/unknowns, entry/SLTP/profit-lock/notional/leverage
threshold change or economic advantage claim.

## Backup and rollback

Backup /mnt/SlotEng/Project/trading/backups/demo_price_evidence_20261018T214610Z/.
Contains original two live files, deployment receipt and deploy_or_rollback.py.
Durable rollback command:

    sudo python3 /mnt/SlotEng/Project/trading/backups/demo_price_evidence_20261018T214610Z/deploy_or_rollback.py --rollback /mnt/SlotEng/Project/trading/backups/demo_price_evidence_20261018T214610Z

Rollback uses original same protected boundary/lock, exact installed-byte guards,
restores old quote/gateway files and consumer-onlyreload. New helper/config and
research data remain recoverable but inert under the old gateway; no deletion.
Rollback guard copy is retained in backup; helper resolves it there in rollback.
Rollback is prepared, not executed.

## Capacity and analytical limits

4096queued records,16MiBsegments,2GiBaggregate quota,1GiBfree-space floor;
no silent auto-pruning. Quota/low disk/queue full is explicit missing evidence,
never a trading gate. Quota may fill BEFORE24h under sustained event rates;
post-close24h is a watch horizon, NOT a guaranteed uninterrupted storage promise.
Any archive/capacity follow-up must retain evidence and report gaps, not overwrite
past outcomes. Status visible in existing consumer.demo_quotes.price_evidence and
status-<run>.json; old run status requires freshness plus actual process check.

Disk IO/SQLite happen off the trading/WS callback; output flush every2s,64KiBbuffer.
Power/process failure can lose buffered final records. Cold readers must mark
partial tail/epoch/reconnect/drop gaps; best bid/ask is not full order-book depth.
The Mark side is still a sampled projection, not trigger-resolution Demo stream.
Recording starts now, cannot repair old APR/STRK/RSR histories. It improves future
evidence but does not yet prove an alternative exit schedule or profitable sizing.
Original18–25October sealed entry window/report26October retained. Main research
goal not complete; next evaluate coverage of new natural outcomes before any
policy comparison. No artificial test order was opened.
