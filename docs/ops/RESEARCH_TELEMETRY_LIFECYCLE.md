# Research telemetry lifecycle

Decision date: 2026-10-01. Deployment authority: TrueNAS `.197`; AI/research host:
`.61`. Collection, historical usefulness and economic viability are distinct.
No research lane grants order authority. Do not delete records as cleanup.

| Lane | Collection state / owner | Reason and evidence use |
|---|---|---|
| Legacy CPC entry quality | RETIRED; TrueNAS cron 4 disabled | Old candidate/route identity, not successor. Repeated identity/cutoff failure. Historical late-entry baseline only. |
| Legacy funding NO_VARIATION | RETIRED; TrueNAS cron 3 disabled | Null classification investigation completed in ADR-057. Historical baseline only; not successor funding-cost labels. |
| EXPLOSION V1 | PAUSED; `.61` remote timer disabled | No successor dependency or current promotion task. Historical observations retained. |
| EXPLOSION target paths | PAUSED; `.61` target timer disabled | Frozen hypotheses retained; unfinished paths do not become decided wins/losses. |
| EXPLOSION V2 cohorts | PAUSED; `.61` cohort timer disabled | FRESH/EXTENDED/MATURE and forward/historical data remain separate in archive. |
| EXPLOSION V2 fixed experiments | PAUSED; `.61` matrix AND host-sync timers disabled | No current approved application in successor. Frozen parameter evidence retained. |
| Successor structure/capture/outcomes/funding | ACTIVE; TrueNAS trading-successor | Required evidence and health for current motor; own immutable records and measured settlement labels. |

## Resource and UI boundaries

The retired jobs no longer start once per minute / every five minutes. Their
archived code consumes no scheduled compute. The telemetry page no longer
polls or renders them; compatibility overview returns RETIRED metadata without
reading their files. Records remain at the original audit paths and are backed
up under `backups/legacy_telemetry_retirement_20261001T120038Z`.

EXPLOSION's `/telemetry` now shows a static PAUSED notice with no script/polling;
main navigation no longer links the paused collector. Archive GET responses
explicitly mark `collection_state=PAUSED`; their snapshot health is historical,
not live service health. Original renderer/template code remains for rollback.
Successor is `/#successor`. Keep Collector,
shared-public market cache and V4 lifecycle/protection/sync out of this cleanup.
Current negative research results are evidence, not a reason to silently delete
the experiment or label it successful. Stopping additional independent research
required its own usefulness decision. On 2026-10-01 the operator asked to release
AI host resources if the changed entry design had no use for EXPLOSION. Source,
deployment and architecture checks found no successor dependency on any of its
ledgers/read models. No active successor phase consumes it; therefore all five
timers were persistently disabled. This is a resource-priority pause, not a claim
that all possible future EXPLOSION research is worthless.

## Verification and rollback

Read cron jobs 3/4 enabled=false and no in-flight old telemetry process. Verify
retired records against backup SHA-256 after crossing the next minute boundary.
Verify legacy compatibility GET is RETIRED, EXPLOSION timers are disabled/inactive,
all five services are inactive/MainPID=0, archive responses explicitly PAUSED,
and unaffected container start/restart evidence. No incomplete path is relabeled.
Source tests prove paused page has no polling/backend file reads.

Rollback: restore UI source from backup/source.tar and SIGHUP UI workers only;
restore original jobs 3/4 enabled flags from cronjobs.json if expressly desired.
Do not restore databases, restart Collector or re-enable V7 execution.

EXPLOSION pause backups: `.61:/srv/ai-server/trading/backups/explosion_paused_20261001T145339Z`
(all ten units, previous enabled state, documents); `.197:backups/explosion_ui_paused_20261001T145339Z`
(previous UI/doc source). For separately approved research resumption, restore UI
source, SIGHUP UI only, then restore enabled flags for the exact five timers from
timer_state_before.txt with systemctl --user enable --now. Preserve all live
ledgers; never replace them with older copies. AI/Nomic and market collectors
were not stopped, and no model process or entire host was restarted.
