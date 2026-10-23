# Natural ready-result waiting measured; continuous coordinator staged only

## First natural observation cohort, original close16:09:59.999UTC

No test order forced. Existing attempt SQLite journal captured after observed
consumer activation; three actual attempts, source/financial Consumer47bafd47.
All timestamp differences independently recalculated; complete Windows/NAS
analysis output byte-exact SHA13f065e6492112f05b56ad9de87ee28d7f04f381a23010e9fdf511afac671b3d.

| Coin | Outer job queue ms | Outer preparation ms | Ready-to-dispatch ms | Observed result |
|---|---:|---:|---:|---|
| GPS | 0 | 881 | 7 | PROTECTED_OPEN |
| SAND | 3 | 2999 | 4477 | PROTECTED_OPEN |
| RVN | 2 | 870 | 2905 | FINAL_ACCOUNT_READ_UNAVAILABLE / ReadTimeout |

These are outer preparation timing, NOT HTTP endpoint start times. The outer
worker pool queue is negligible in these samples. SAND read-ready atclose+5s
but starts dispatch atclose+9.477s, after GPS completes its4.184..9.140s
preparation/configuration/final-account/entry/protection path. RVN read-ready
atclose+10.337s but starts at13.242s, after SAND's path ends around12.909s.
Thus actual later-ready results are waiting behind the sampled-ready batch,
consistent with the unchanged Consumer.cycle control flow and prior fake probe.
This is not an inference from a0ms preparation stage anymore.

RVN has only758ms until the established final-read deadline at dispatch start;
quote212ms and configure282ms further consume that budget. Final-account stage
then reports265ms and ReadTimeout, completing aroundclose+14.003s. Do not invent
an exact HTTP start, rule out all network contribution or promise earlier
dispatch would have filled/profited. Its missed-entry profitability is UNKNOWN.
This cohort does not prove the causes of all ten older failures or seven older
common-rebound losses. GPS/SAND profitability is not established by protection.

## Architectural correction component, cold only

New staged_successor_ready_cohort accepts newly ready distinct candidates while
other already-started workers are reconciling/protecting. Reuses BatchAdmission
POST serialization and stop-intent guard; caller must keep the same V4 write
lock and financial worker. At most10 simultaneous workers, bounded1044 source
identities, existing0.2s cadence. No fixed10 TOTAL-attempt lifetime cap added.
It supplies no signal, geometry, sizing, authority, deadline or price prediction.

Started work always drains, including source-read/journal callback failures;
remaining completion callbacks are still attempted. An unknown/unprotected
worker's stop prevents later admission without canceling already-started work.
Distinct identity/symbol dedupe retained. Seven tests PASS each host, including
second-ready starts before first protection finishes, stop/drain, duplicate,
source failure, callback failure and bounds. Initial stop test lacked ordering
between worker-start and stop publication; fixed the fixture to assert AFTER
stop intent. An intermediate component lacked remaining callbacks on source/
journal failure; fixed before acceptance and added test. No failed run greenwashed.

IMPORTANT: the staged library is NOT imported by the production Consumer and
does not yet have complete real Consumer/dispatcher/account/quote/pause/expiry
integration coverage. It is NOT deployed and NOT claimed a fix. Next integrate
under fake-gateway full-boundary tests before any guarded Demo rollout. Keep
original15s deadline, operator max10 positions/max100 notional/risk allocation,
final account freshness, exact-ID preflight, irreversible-write reconciliation,
SL/TP and protection-failure batch abort unchanged. No hindsight gate introduced.

Live financial Consumer remains47bafd47 (observation only), nativec9 unchanged.
Cold component/report/docs only in this phase; no service/config/order/Collector
change or extra public/signed request. Root economic-source-loss cure OPEN.
Rollback discard this cold component/evidence or restore ops docs, not cash.
