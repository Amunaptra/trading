# Successor continuous-ready integration and Demo rollout — 2026-10-13

## Root cause and correction

The existing consumer sampled ready candidates once and drained that sampled
batch, including entry reconciliation and SL/TP protection, before revisiting
later-ready reads. Three frozen natural attempts already established ready wait
of 7/4477/2905 ms; this is separate from outer read execution time. The final
candidate reached dispatch with 758 ms of its existing final-read budget left.
This does not prove an earlier fill or a profitable counterfactual.

The existing batch coordinator now accepts staggered ready candidates while
started workers finish their protection. Simultaneous workers stay bounded by
the existing operator maximum of ten; prefetch credit subtracts active workers.
The sealed outbox, original expiry, exact identity, allocation/reservation,
final per-entry account check and existing serialized entry POST admission
remain authoritative. A source/callback failure drains already-started work.
Unknown entry outcome or protection failure stops later entry admission.
There is no new strategy gate, deadline extension, financial policy or service.
Status publication re-reads activation so an operator pause during a cohort
is not displayed as ACTIVE_DEMO after the cohort finishes.

## Verification

100 tests on Windows: 99 passed, one DuckDB dependency skip.
100 tests on NAS host staging: 99 passed, the same dependency skip.
100 tests inside the live container image, with BOTH staged modules loaded:
all passed, no skips, 65.851 seconds. Exchange endpoints were fake; database
tests used temporary stores. Real submission/protection/recovery paths were
exercised without sending a real order.

Eight integration cases cover staggered-ready entry during first protection,
operator pause (including published status), protection failure and emergency
exit, unknown submission, source failure with protection drain, original expiry
and prefetch credit. Existing regression tests cover capacity with external
positions, duplicate reservations, durable claim/crash recovery, exact protective
ownership and full/legacy outbox binding. This is engineering correctness,
not economic qualification.

Initial failed staging runs were retained in tool outputs: missing stage source
directory, missing fixture configurations, crash child launched from the wrong
working directory, and a finite activation mock lacking the extra status read.
These were resolved and the whole group rerun; no live financial fallback added.

## Live operation evidence

Host: 192.168.100.197, trading root /mnt/SlotEng/Project/trading.
Changed ONLY runtime files:

- execution_layer_v4/successor_demo_consumer_v2.py:
  47bafd47cfc86f61a43750522bc9987782a5afc035f758cf5650906e45abd338
  -> 7667bee5c7b8b63a888a46ac6bf8e8e32905037202c896cb1a8f98089820e81a
- execution_layer_v4/src/successor_batch_v2.py:
  37956496735cfb896c28193aa1da227c1ed7013709e78b489071056573ea253b
  -> 0af5d73670c3ea0ac2187ed2b2434896a3a3ebf1350007ff009001fe59504fb8

Backup: backups/successor_ready_cohort_20261013T170204Z (BOTH old modules).
Deployment: guarded script --apply inside ix-trading-v4-manager-1, under the
existing V4 shared write lock, zero pending initial reads, fresh ACTIVE_DEMO
and four recorded FILLED/protected reservations, no unsafe/in-flight reservation.
Close-corridor refusal and two busy-lock refusals changed no runtime code.
Only idle consumer PID517196 stopped at 17:02:04 UTC; existing manager launched
PID523666 at 17:02:12.999 UTC. Manager, Collector, UI/lifecycle/profit-lock and
other projects were not restarted. Normal startup reads remain possible.

Read-only proof at 17:02:33 UTC: new singleton, fresh ACTIVE_DEMO, all four
recorded reservations without recovery-required flags, zero new process attempts.
Native source c9b35268... and entry policy/operator limits/settings/activation
hashes unchanged. See backup deployment.json and activation_verify.json.
This proof is NOT a new signed exchange verification of the four protections.
Durable history remains intact; process counters reset as expected on reload.

## Rollback and remaining work

Use the staged deploy_successor_ready_cohort_guarded.py with --rollback
/srv/ai-server/trading/backups/successor_ready_cohort_20261013T170204Z.
Default is preflight only; --apply restores BOTH pinned old modules and renews
only the idle consumer using the same write-lock/idle checks. A rollback must
then receive a fresh singleton/runtime proof, not just successful file copies.

Next: capture natural attempts from the new started_at_ms, compare actual
ready-to-dispatch waits, and retain unknown/error outcomes as well as fills.
No new natural cohort was present in the first activation proof. Do not claim
the live scheduling effect already measured. The original source-loss/expectancy
goal remains OPEN; this correction does not establish profitable direction,
repair common-market reversal or qualify a replacement strategy.
