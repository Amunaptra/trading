# Successor clean evaluation after protection repair

Authority: TrueNAS 192.168.100.197:/mnt/SlotEng/Project/trading.
User explicitly requested clearing closes and correcting unprotected entries.

## Result and scope

Clean entry boundary: 2026-10-05 09:54:17.829 Europe/Bucharest
(06:54:17.829 UTC), entries_from_ms 1791183257829.
Evaluation id: successor_protection_clean_20261005. This is a reporting epoch,
NOT a new strategy version or signal threshold change.

Current motor closes/statistics reset to zero. All 104 canonical closes,
original outcomes, commissions and actual PnL remain in JSONL and DuckDB.
Observed archival net 20.212400 USDT, unchanged by cleanup. VELVET +1.63311291
and BR -4.90233782 are BOTH execution incidents and excluded from strategy
evaluation. STRK/SAND and older entries remain pre-clean-start, without inventing
an economic interpretation. Synthetic smoke cohort remains separate.

## Data flow and ownership

1. Reservations retain permanent execution_incident on recovery failure.
   save_protection may clear recoverable health flags but never this evidence.
   This is conservative execution uncertainty attribution, not proof that every
   transient failure left a position naked. No entry gate was added.
2. Existing cold close sync carries original candidate ID, uses exact SQLite
   primary-key lookups read-only and appends evaluation metadata to closes.
   No historical JSONL is introduced as a live decision input. Identity is
   checked against the frozen V4 intent hash.
3. Only natural, post-boundary entries with verified protection, matching
   identity and no incident/emergency-exit history enter evaluation. Missing
   evidence is visibly classified as unverified, not assumed successful.
   Entry timestamp determines the epoch; an old late close cannot re-enter it.
4. DuckDB canonical financial view remains complete. Separate view
   lake.v4_successor_strategy_evaluation selects eligible rows; read model
   retains annotations. Financial summary and strategy summary are distinct.
5. UI reads bounded projections only, applies exact evaluation id and entry
   boundary, and separates current stats from the archive. Its DB comparison
   uses the same evaluation scope. Incident rows show an explicit archive label.
   No financial outcome is overwritten to manufacture a better win rate.

## Protection fix and proof

The weighted fill identity, tick normalization, verified two-leg protection,
lost-ACK/partial-fill immediate recovery, single-claim owned reduceOnly close,
and stop-new-entry behavior are retained from
SUCCESSOR_PROTECTION_FAILURE_SAFETY_20261005.md. Technical repair is NOT
strategy profitability validation. Previous actual ETH fault test exited in
2.131s after its actual Demo fill; no new test trade was needed for cleanup.
Network/exchange outages can still create an exposure interval; unknown state
blocks further entries rather than claiming nonexistent protection.

64 scoped Linux tests PASS, zero skips: dispatch/reservations/intent/protection/
consumer batch/evaluation/UI cohort/DuckDB/close sync. Earlier selected 50-test
run also passed; these overlap and must NOT be summed. Tests include incident
winners and losers, repaired-health evidence retention, entry-vs-exit boundary,
synthetic/missing proof exclusion, archive totals, and idempotent DuckDB view.
Live JSONL/DuckDB parity: count/outcome/latest20/net all true, 104 rows, current0.
At 09:59:15 local, Demo ACTIVE, orders enabled, active reservations empty,
64-member source healthy. UI0 closed/0 positions, archive104, DB current0.

## Deployment and rollback

Backup: backups/successor_clean_evaluation_20261005T065250Z. Contains source
preimages, activation, canonical close/read-model snapshots and consistent
SQLite evidence backup. Extra UI/DB test preimages are under cp --parents path.
Do NOT restore reservation SQLite or stale financial history over live data.
Pause sealed activation under shared V4 write lock, back up, install checked
files, refresh only exact successor consumer child, run tests/project under
existing close-sync lock, HUP only gunicorn UI workers, then restore prior
authorized Demo activation. No container/App/manager/source/Collector restart.
The supervisor can briefly spawn a second consumer which exits via singleton
lock; deploy initially refused that transient exact-child count, then refreshed
the sole persistent consumer. This refusal did not restore entry authority.

Code rollback: pause entries, inspect current reservations, restore exact source
preimages, refresh scoped consumer/UI workers. Evaluation rollback must be an
explicit reporting policy change; never silently reinclude incidents. Removing
the new policy restores legacy reporting behavior, so do not remove it casually.
Operational install evidence: research_lab/reports/successor_clean_evaluation_deploy.json.
