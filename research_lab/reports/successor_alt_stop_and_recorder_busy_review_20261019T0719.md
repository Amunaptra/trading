# 19 October 2026 07:19 UTC — new ALT stop; recovered recorder SQLite contention

## Bounded population / fresh process

TrueNAS192.168.100.197, actual manager successor_demo_consumer_v2 PID1375297,
epoch1792386988798, ACTIVE_DEMO/ordersON,450msfresh. Original source/financial/
seal hashes and exact approved recorder-repair receipts checked. Canonicalparity
952/952 alltrue.76closed/3filled/8expired/1zerofill/1resetUNKNOWN preserved.
Only one newly observed canonical close: ALTlongcandidate
2bb45c74197b61208a1e7c681239c5e6d00c268bbe9184f250c384ea41533a5d.
Do not confuse it with the earlier ALTwinner df417922...+.91256288. Prior75closed,
all winners, open/unknown and ARCincident retained by reference, not replayed.

## Decision / quote / protection / cash

Exact original native CLOSED_5M_RETEST_RECLAIM reproduced: firstcross05:04:59.999,
signal05:09:59.999UTC, sourceclose.008976/base.008907/rawSL.008857/rawTP.009214.
OriginalcontextTRANSITION/UP confidence.46613; hourcontext not proof of edge.
Claimquoteage363ms/exchangefill629ms; sourceclose-to-fill8.300seconds. Actualentry
.00898 at05:10:08.299UTC,11110units, sourceclose displacement.03361sourceR.
Exact local HTTP POST clock not retained; quote claim/fill clocks not conflated.

InitialverifiedSL1000000246342526, clientv4stop_ALTUSDT_c9fbb2bc5fd5,
issued.00886/11110qty; initialTP1000000246342528 issued.00921, laterCANCELED.
Same originalstop FINISHED -> ownedchild316092803 FILLED11110 at.00886,
06:52:54.065UTC; trigger06:52:54.064 -> child1ms. Flat/closure_ready true,
remaining0. No executionincident retained. No missing bracket or stop-delay proved.
RawsourceSL vs initialissuedSL differs by risk-tightening grid normalization,
not a later profit-lock move. Initialrawrisk1.36653 less .03333normalization
=1.3332loss at issuedtrigger. Fill-vs-issuedtriggerdifference0; fees.09910120,
net-1.43230120excludingfunding. This is cash identity, not recoverable profit.

Originalsource positively located once,27,235,234bytes; Publicforwardpath
26,221,826bytes, immutable packet retained.20preexitPublic5m closes; firstclose
.008909 nearbase, later favorable excursions, finalpreexitclose.008885 reenters
base. Fullyheld19bars, favorableextreme.63025sourceR; sampledMarkpeak.58163R
incomplete. PublicLast is not DemoMark/executable depth; straddling extrema not
used. No ignored profit-lock trigger proved, no new exit rule qualified.
Entry occurred during old quota gap; two later recording gaps also affect this
holding period. No complete tickMFE or alternative-exit simulation is claimed.

## Newly retained actual error cause: read-only SQLite busy

RecordercurrenterrorNULL,active_gapNULL,writeralive,queue0,1,150,981records,
30watched,quota1.0492%of256GiB. writer_errors2/gap_count3: one old imported
quota interval plus TWO new recovered intervals. Persistent last_error is
OperationalError:database is locked, so cause is now retained rather than erased.

UTC observed busy/recovery windows:
-06:30:39.490 ->06:30:43.490 (4seconds; local09:30:39–09:30:43).
-06:46:16.642 ->06:46:20.648 (4.006seconds; local09:46:16–09:46:20).
Unknown coverage begins at preceding successfulworkerwrite .201seconds before
each observed error. lost_record_count remains null, NOTzero.

Installed recorder has exactly one SQLite path: RO reservationledger refresh,
connecttimeout.2seconds. Its shared catch clears recordingwatches and retries
after2seconds; maintenance retries then restores them. Live RO metadata query
confirms journal_mode=delete/query_only=1. Production ledger writers use existing
BEGINIMMEDIATE/DELETE; actual contending writer/process/transaction duration is
NOT retained, so do not attribute it to a specific trade/commit or syscall.
Busy read is isolated to recording; do not call these Binance outages or proof
of financial execution failure. This ALT stop occurs later than both gaps and
has conserved originalSLchild cash; no causal loss attribution to busy reads.

Reproduced unchanged actual recorder.refresh_owners in a TEMP ledger by holding
a separate EXCLUSIVE SQLite fixture lock beyond200ms: same database-is-locked
error; after release, next refresh succeeds. Also passed in actual Linux image
with socket.connect denied; no production ledger or file changed. This fixture
models the blocking mechanism, NOT the identity of the production lock holder.
Two local artifact/reproductiontestsPASS, one actual-image fixturePASS.

## Narrow proposal only — no repair authority expanded

If transient recording gaps are to be reduced, restrict a change to the recorder:
bounded background retry/backoff for SQLITE_BUSY/LOCKED; persist attempted-read
and stale-manifest coverage metadata. Consider retaining last-known watched
ownership for a strictly bounded stale interval with explicit freshness labels,
never pretend newly opened owners were recorded or old data remained current.
Validate timeout/resource limits, eventual refresh and gap accounting in fixtures
before any controlled audit-only rollout. Do not change shared ledgerjournalmode,
transactiondurability, trading locks, entrygates or thresholds. No patch applied.
Current automatic recovery already works; this proposal concerns evidence gaps,
not a demonstrated cure for trading losses. User approval needed before production
change; prior permission was implemented and does not authorize indefinite tuning.

## Next immutable checkpoint

/tmp/successor_post_clock_epoch_20261017/heartbeat_20261019T0719_v1.json
SHAc10e5938fe363504098ac98ab8faa17c7eeea996610fd93fdc078b47ab8e18af.
Coldreader MUST --approved-capacity-repair. Localparentpacket
data_lake/research/successor_risk_exit_math_20261019_v1.
Subset successor_alt_stop_20261019T0719_v1/capture.json SHA
0454762e220c5e11e85a8543ec7324d83a3426bd37b34dbdb22f9066ef9a3644.
Analysis/source/path frozen; do not rerun --capture or replay ALT asnew. No
new Binance request, production/code/config/order/restart/entrydisable change.
Originalseal18–25OctUTC/report26OctUTC unchanged; economicsgoal unfinished.
