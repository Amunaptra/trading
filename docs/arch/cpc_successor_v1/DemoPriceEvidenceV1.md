# Approved evidence-only Demo recording, v1 — 19 October 2026 local

Human approved recording already-received Demo prices after path-coverage report.
No new REST call, websocket subscription, symbols, transport endpoint or market
feed is introduced. The existing consumer's normal sockets remain the producer.
One in-process background worker, not a new service/timer/daemon, writes evidence.

Truth/ownership: existing successor reservation ledger and original owner fills;
recording does not update the ledger, settings, plans, orders or price cache.
Candidates lacking proven entry are not selected. Active owners have priority;
closed proven owners are watched24hours after actual recorded closure. At most256
owners retained in one watch set; omissions counted, not hidden. Restart coverage
starts at new writer epoch; pre-start events are not invented. Late discovery and
bounded lookback mean candidate coverage is not universally complete.

Hot path: raw received bookTicker observation -> watched-symbol membership ->
bounded scalar copy -> put_nowait into4096-record queue. No disk/SQL/network/wait.
Rejected or stale raw observations may be recorded but are NOT attested accepted
decision quotes. Existing validation, get(), timestamps and decision cache remain
unchanged. Quote hook and status errors are isolated from trading behavior.

Cold path: existing SQLite RO refresh and two existing Mark projections sampled
every2s. Raw book fields E,T,u,b,a,B,A plus stream identity, connection generation,
local wall/monotonic receipt clock, owner candidates, manifest generation retained.
Mark publication clock remains source_generated_at, exchange clock NULL; sampled
Mark cannot be described as tick-complete. No exact alternate TP/SL fills claimed.
Top-of-book size is NOT full depth or a full-quantity executable-fill guarantee.

Append-only JSONL schema DemoPriceEvidenceV1, per-process run UUID and sequence,
16MiB segments,256GiB aggregate quota,1GiB free-disk minimum,32768-file maximum.
Capacity amendment explicitly approved19October2026; no allocation in advance.
No automatic evidence deletion. Quota/low disk/full queue produce explicit error/
drop counters and incomplete coverage; disk problems never pause entries. Worker
flush interval2s with64KiB userspace buffer: process/power failure may lose final
buffered rows; not durable-tick-complete. Reader must reject malformed partial
tail, retain preceding complete lines and mark epoch/tail coverage incomplete.

Output data_lake/research/demo_price_evidence_v1/, status-<run>.json and existing
consumer demo_quotes.price_evidence health. Owner manifests record current states
and actual entry/exit clock; candidate reuse is not joined by symbol alone.
No private credential/header/auth response is recorded. SQLite work bounded,
read-only; one Linux flock prevents duplicate writers. Missing ownership/storage
means degraded evidence, not a fabricated empty successful dataset.

19October capacity/health amendment: health_history_v1.json is a bounded atomic
diagnostic snapshot, not an event or price source. Last observed error and time,
last recovery, active unknown-coverage interval and up to32 completed intervals
survive worker reload. The total gap count survives trimming of the recent list.
Legacy status is imported once; first observed error time is not inferred as the
exact first failed event. A successful new write plus maintenance flush is needed
before marking storage recovery. Epoch transitions remain incomplete coverage.
The known03:50:54.828–05:16:28.657UTC recording interruption remains UNKNOWN;
raising quota does not reconstruct lost ticks. No automatic deletion/compression.
Status exposes total recording bytes/quota/fraction for subsequent monitoring.

Policy resource config execution_layer_v4/config/demo_price_evidence_v1.json is
recording-only; no entry/exit/financial tuning. Original prospective seal/window
unchanged; source-file byte changes must be reported as approved evidence-only
deployment, not silently treated as identical pre-seal binaries. Consumer reload
reconnects its NORMAL sockets and performs normal reconciliation; zero new
recorder-specific exchange requests is distinct from claiming zero ordinary
trading transport activity during deployment.

Deployment must: timestamped backup/rollback; exact staged tests in actual image;
same V4 writer lock; fresh existing private snapshot and exact protected ownership
or verified flat boundary, no pending/unknown write; consumer-only controlled
reload, no App/container/server restart. Then prove actual new process, recording
events/status, unchanged financial settings/activation/evaluation/seal and owned
protection. Do not declare complete merely because files compiled or tests passed.
