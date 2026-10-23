# 5m aggressor participation, existing owner end-to-end — 2026-10-12

## Scope

Two representation gaps were reproduced: transport normalization discarded
quote/taker/trade counts, then bounded admission discarded the remaining extras.
The current changes preserve participation under the existing 5m feed owner.
No new service, subscription, market endpoint, frequency, strategy threshold,
side gate, order source, sizing or protection rule was introduced.

`public_5m_feed_v2` adds an ancillary observation after original normalization.
`entry_admission_v2` retains bounded observations. `bar_volume_v3` same-price merge
preserves first price receipt/volume behavior and merges ancillary observations.
New `aggressor_flow_v1` and `aggressor_flow_observations_v2` normalize quantity units,
separate missing/invalid/zero/conflict, and preserve independent observation clocks.
`run_coverage_feed_v2` archives original inputs in its existing PATTERN_EVALUATION
record AFTER market admission. It does not expose flow to native decisions/jobs/
financial outbox or expand hot UI. Measurement occurs in cold replay, not hot loop.

At most three observations/bar: first unknown, first complete, first conflict.
No later completion is backdated. Original price schema/IDs/TTL/source geometry
are unchanged. A valid numeric unit representation cannot cause false conflict.
Warm history remains an explicitly price-only 32 MiB cache; flow belongs to cold
audit, not replayed authority. After restart, uncaptured old flow is MISSING,
not neutral or refreshed. Reconnect/REST observations retain actual receipt times.

## Verification

108 tests passed both Windows and existing NAS maintenance Python environment.
They cover real worker fixtures, both sides/source projection/geometry equality,
duplicate and repair, strict clocks/conflict, actual archive->measurement identity,
24-bar checkpoint (nonempty), 522/1024 scope, socket acknowledgement/disconnect,
history priority, outbox, expiry, bounded audit failure and status projection.
NAS host Python first failed due to missing pandas; no packages installed. The
successful rerun used existing container dependencies in isolated `/tmp` only.

522-member synthetic maximum-three-observation rehearsal: additional queue
1,630,334 bytes vs existing 33,554,432-byte ceiling; maximum compressed archive
2815 bytes. Cache JSON 23,653,386 bytes, price checkpoint JSON 5,725,818 bytes.
Local rehearsal .837 s, NAS 1.562 s, NOT live latency/RSS or worst entropy proof.
Earlier prototype recomputed measurements on the hot path (NAS3.900s), replaced
by input preservation/cold measurement rather than relaxing the entry deadline.
No finance/source model change; evidence of economic improvement is absent.

## Deployment and rollback

Host `.197`, project root `/mnt/SlotEng/Project/trading`. Four changed modules and
two new helper modules, installed from tested hashes. Backup:
`backups/successor_flow_owner_20261012T182539Z` (before/after JSON included).
Only `ix-trading-entry-v2-feed-1` restarted; process start18:25:44UTC. V4/Collector/
other projects unchanged. Financial source/config hashes matched before/after.
Startup inspection: healthy container, connected/acknowledged,522price histories
restored, zero rejected, checkpoint save successful, no committed audit backlog.
This startup check alone does NOT prove closed-flow ingestion.

### Actual closed-event proof

`successor_flow_owner_live_proof_20261012_v2.json`, captured18:31:01UTC, the
18:30UTC close: ALL522new closed receipts OK, ALL522pattern archives committed
and replayed from the original observation inputs, zero unavailable archives.
Each input hash/within-tail chain verified; terminal record matches the pinned
durable head. No genesis/full-history claim. First v1 proof had494committed of522
while writer was draining; retained, not overwritten or passed off as fullscope.

Current-cycle max close-to-evaluation5975ms, zero above15s. Audit high-water
5,001,434bytes vs33,554,432ceiling; subsequent uncommitted/queued rows zero.
522price histories saved again in7,853,930bytes, no checkpoint save/reject errors.
These are one live-cycle observations, not permanent latency/memory guarantees.

Container healthy; source status STILL DEGRADED for6canonical1hmissing/conflicting
contexts. This independent context issue is not fixed and must not be hidden by
the successful flow path. Existing516ready contexts/522scope remain distinguishable.
Guard/candidate hashes match. No financial rule, V4/Collector or protection change.

The live proof must read a bounded committed segment tail, verify each hash/link
and its terminal durable-head anchor, and replay every new archive in that tail.
This verifies within-tail commitment, not genesis/full historical chain or full
market representativeness. Actual closure proof is stored separately when ready.

Rollback: restore the four exact backed-up modules; remove ONLY the two newly
installed helper module files listed in deployment_before.json; restart ONLY the
same feed container. Retain new cold audit evidence, never truncate/reset it.
Native source and market/V4 settings must still match recorded guard hashes.

## Goal status

This fixes a specific data representation path, not the economic cause of all
stops. The existing price/geometry source remains economically unqualified;
OI sign and previous flow-ridge prototypes did not establish robust expectancy.
Next: use causal same-clock participation + positioning + original opportunity
population to qualify a genuinely distinct mechanism; keep costs, stop geometry,
unknowns and unseen chronological outcomes. No further ad-hoc gate or retuning
of rejected models. Goal remains OPEN.
