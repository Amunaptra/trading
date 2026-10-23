# Recorder capacity and durable diagnosis repair LIVE — 19 October 2026

User explicitly approved capacity and error-history repair, with ample storage.
Authority:TrueNAS192.168.100.197:/mnt/SlotEng/Project/trading. No mainnet authority.

## Outcome

At08:16local(Europe/Bucharest), consumer-only protected reload completed.
Recorder resumes raw already-received Demo book observations and sampled Mark
projections. No new recorder REST/WS/subscription was introduced. Existing16/16
connections and456symbols confirmed after reconnect; all three exact held
owners XMR/BOME/ALT retain quantities and original currentSLTP IDs before/after.
Consumer PID1326408->1375297, epoch1792386988798, ACTIVE_DEMO/orders_enabled=true.
No App/container/server restart, no financial config/SLTP/entry/exit change.

Only two production files changed:
- execution_layer_v4/src/demo_price_evidence_v1.py
- execution_layer_v4/config/demo_price_evidence_v1.json

Quota2GiB->256GiB (274877906944bytes),16MiB segments unchanged. Startup metadata
file bound4096->32768 allows the larger journal. It is a ceiling, not a reserved
allocation. Filesystem has about8.3TiB free. No old evidence is removed, moved or
compressed. All131 old journal files SHA256/size match before and after reload.
At05:17:32UTC,9,063 records written in the new run, queue0/currenterrorNULL/no
new writer errors/drops,31watchedsymbols,2,153,221,713bytes/.7833% ofnewquota.
Normal future rates/watch-population changes still require quota monitoring;
256GiB is not a promise of unlimited full-period completeness.

## Persistent diagnosis and explicit gap

Bounded atomic health_history_v1.json retains last observed error, recovery time,
active unknown-coverage interval, last32completed intervals and total gap count.
Imported legacy quota error persists even though currenterrorNULL. A maintenance
retry without a successful new write cannot mark recovery. Existing offer, owner
refresh, Mark sampling, write_record and start ASTs are unchanged; extra work is
off the quote hot path. Corrupt/oversized health input degrades recorder, never
changes trading. 2second buffered status/history persistence is not power-loss
durability or exact missing-event counts.

Retained gap03:50:54.828–05:16:28.657UTC =06:50:54.828–08:16:28.657local.
Start is last successful worker-write time, not proof of the first rejected tick;
lost_record_count=null. No fabricated Public/Mark backfill. Four earlier transient
error causes remain UNKNOWN; the newly preserved quota diagnosis does not explain
them retroactively. The original prospectiveseal/window is unchanged; deployed
recorder source bytes are explicitly an approved audit-only amendment.

## Verification and reproducibility

Actual production image, staged exact helper bytes:67testsPASS/0failures/0errors/
0skips; socket.connect denied throughout. Includes Linux worker failure/recovery,
capacity above old cap without bulk allocation/deletion, legacy gap import,
durable history reload, bounded history and existing execution/protection tests.
LocalWindows suite16PASS/2Linuxskips is NOT substituted for those actual-image tests.
These are technical safety checks, not economic proof.

Timestamped backup:
/mnt/SlotEng/Project/trading/backups/demo_evidence_capacity_20261019T051617Z.
Contains old helper/config, prior consumer/private snapshot, all131journal hashes,
deployment receipt, actual-image testreceipt, source diff proof and live proof.
Deployed helper SHA f6733da995ca3eedb77147309556b3172c27e87cff2965c7b90e74e3c73fcf8c.
Config SHA b0c5f90589077fdbd3b922d51fca51ff4d8f1ba055972d58ebd7521e72ecae08.
Deployment SHA5a77e1fd9121b4dc9e118fe6574a9a502e229672a4113c87b578ea1909d02fe8.
Liveproof SHAdba70a43a26cb4523b446cf87ebe2a62cbbdc184358d45e4dfb65c80f5bbfe88.

Commands, from TrueNAS:
sudo python3 /tmp/demo_price_evidence_capacity_20261019/deploy_demo_evidence_capacity_20261019.py
sudo python3 /tmp/demo_price_evidence_capacity_20261019/verify_demo_evidence_capacity_20261019.py
Both guarded one-shot receipts exist; do not rerun deployment. Tests runner
tools/test_demo_evidence_capacity_in_image_20261019.py uses temporary staged files.

Rollback (only at a fresh exact-protected/flat boundary, no pending writes):
sudo python3 /mnt/SlotEng/Project/trading/backups/demo_evidence_capacity_20261019T051617Z/deploy_or_rollback.py --rollback /mnt/SlotEng/Project/trading/backups/demo_evidence_capacity_20261019T051617Z
Restores only old helper/config and reloads consumer, never deletes journals or
health history. Old2GiB quota would stop recording again; not a capacity remedy.
New worker may perform ordinary reconciliation/reconnect; zero extra recorder
requests is NOT a claim of zero normal trading transport during reload.

## Subsequent audit boundary / unresolved work

Cold reader tools/capture_successor_delta_after_evidence_20261019.py now requires
--approved-capacity-repair to acknowledge the exact approved receipt/liveproof,
two changed paths and new process epoch while retaining all financial/source/
original seal pins and original entry-cohort boundary. No bypass/ignore-drift flag.

NEXT/tmp/successor_post_clock_epoch_20261017/recorder_repair_after_20261019_v1.json
SHA5ef879a5b924344cb2ea5331b4a1f85fb23bdd44a2219a8120ee4b10a8bf902c.
Localpacket data_lake/research/successor_risk_exit_math_20261019_v1.
75closed/3filled/8expired/1zerofill/1resetUNKNOWN retained. Pre-repair05:11delta
has two new closes since04:12: ALTPL+.91256288 and STRKstop-.76458374,
combined+.14797914exfunding, owned cash/brackets checked. STRKcandidate
16ddfcb65b510b6893d36ae48c19a32d1f48b7fdbc1192d89030becac5411514 requires
the NEXT bounded original-source/path stop review from recorder_repair_before
capture; not yet done, do not silently skip it because later owner checkpoint is75.
No new close during repair. Earlier winners/open/resetUNKNOWN/ARCincident kept.
Economic goal unfinished;18–25OctoberUTC/report26OctoberUTC unchanged.
