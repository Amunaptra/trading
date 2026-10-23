# Missing-candidate attribution and LIVE commission signing repair — 2026-10-14

## The42native/no-attempt arms are now attributed

Retained all six market/publication audit kinds from the same pinned spans:
869verified records (338queued,336results,49resource-deferred,146publications).
The two queue/result count differences are at the broader pinned-span boundaries,
not unresolved jobs among the selected111native entries. All selected111 have
their original market-result identity. Publication precedes final job-result
audit by design and is not a race defect.

| No-attempt attribution | Count | Public target first / stop first |
| --- | ---: | ---: |
| Current cost/target/room geometry | 24 | 7 / 17 |
| Current book no longer beyond original breakout | 4 | 1 / 3 |
| Market read unavailable | 14 | 8 / 6 |

All69market-ready entries appear in a durable publication before the ORIGINAL
close+15s deadline and have an attempt record (44owned/25without reservation).
There is NO proved published-but-lost candidate in this selected population.
Missing attempt was not evidence of a dropped order. Do not loosen cost/basis/
spread/geometry checks from hypothetical Public target labels.

The14read failures split into7Demo timestamp rejections(-1021),3invalid Demo
symbols(-1121),3commission transport failures,1Public-depth transport failure.
Six of the7timestamp-rejected arms are long: MET/VVV/W/BTW/SOL/GALA. In the Public
source-price diagnostic all6later reach the original target before stop; the
seventh is MOVR short, Public stop first. These are NOT executable Demo profits
and do not prove later V4 checks or fills would have accepted them.

## Proved root defect: read-only signer ignored its inherited configuration

`entry_market_capture_v2.build_demo_commission_reader` inherits BinanceClient,
but manually encoded recvWindow=5000 instead of using self.recv_window. Existing
LIVE settings already specify recv_window=60000. Selected timestamp failures
had measured HTTP elapsed5903..6017ms. Server clock offset/internal processing
was not measured, so elapsed time alone is not a complete timing diagnosis;
the contradictory hardcoded window is directly proved in code and regression.

Three new regression cases failed on the old module. The corrected reader now
uses the existing configured window and reports the numeric chosen window in
the market read counters. No new retry, no new fee, no cache substitution, no
future-shifted timestamp and no setting change. If no window is configured the
existing5000default remains; explicit10000is respected rather than forced60000.
The signal's ORIGINAL15sTTL, book/fee age contracts and all admission limits stay.

- OLD:585231ffc4387e03709c94fefb92d46523e5e4071793d9e776086b86b66097ef
- NEW:bf48f5b8c950a4772be79e5dc41fec1d52733b7b91d60004870973149694d926
- Applied2026-10-14T16:47:58.606Z =19:47:58 Europe/Bucharest.
- Backup:`/mnt/SlotEng/Project/trading/backups/commission_receive_window_20261014T164758Z`.
- Only`ix-trading-entry-v2-feed-1`reloaded, StartedAt16:48:02.987902076Z.
- V4manager/Collector retain their exact Oct10StartedAt values. No App/server or
  other project restart. Their live files/settings/entry/PL hashes unchanged.

## Tests, activation and rollback

56tests PASS Windows and V4production image;24focused tests PASS actual feed
image, all zero skipped and no exchange calls. Includes default/configuredwindow,
signatures/GET-only allowlist/no-retry, original TTL, capacity and outbox safety.
Read-only feed rootfs prevented Docker cp; files copied into writable/tmp via
archive extraction. Ownership restoration was denied, but source hash and all
24tests verified content. Receipts in tmpfs are read with docker exec, not cp.
No permission/readonly-mount changes were made.

Deployment checks exact old/new hashes and settings/source/PL pins, fresh idle
feed, empty jobs/audit queue, checkpoint availability and an off-close time.
Atomic single-file replacement with uid/gid/mode retained; backup before write.
Graceful scoped feed restart preserves history checkpoint. The deployer sends
no exchange requests or orders; the restarted feed performs its normal reads.
Rollback uses the sealed helper with`--apply --rollback <exact host backup>`;
it verifies the recorded backup/current hashes, restores only this module and
reloads only this feed, never unrelated settings or project containers.

## Natural live proof and remaining risk

At16:50:25Z, AVAX/AAVE/BOME natural market jobs complete with
`demo_commission_recv_window_ms=60000`,one fee GET each,no numeric exchange error.
No explicit verification API request. This proves deployed behavior, not profit,
nor a promise that timestamps/transports can never fail again. Early startup
proof has connected/acknowledged sockets,0history repairs, but contexts still
warming248cached; do NOT call the full source healthy until warming is checked.

Health refresh16:53:52Z:516contexts cached,0history repairs,sockets connected/acked.
Six symbols remain canonical1h-missing-or-conflicting: CT/DOS/MARSCOIN/PONS and
哈基米/牛来 (all USDT). Feed accurately remains DEGRADED for these6, not reported
as globally healthy. No missing context was invented or bypassed. The narrow
8MB audit tail no longer contains earlier natural reads; later proof explicitly
references the immutable16:50 positive proof by hash rather than pretending no
natural read ever occurred or relabeling those old requests as new observations.

Six forensic stage tests PASS both hosts; full parsed trace output comparison
is required before sealing. Their checks include checksums, original deadline,
unknown-not-rejected stages, publication-before-finish and full111denominator.

The invalid-symbol CAP/BILL examples are absent from frozen demo_compatible_symbols,
but that manifest's negative eligibility is historical. Do not silently restrict
the Public source or assume old negatives remain authoritative; reconcile fresh
execution eligibility separately. Transport failures remain explicit/fail-closed.

Root loss remedy remains OPEN. This repairs an actual long-opportunity transport
defect; it neither validates the source's short expectancy nor cures false breaks.
