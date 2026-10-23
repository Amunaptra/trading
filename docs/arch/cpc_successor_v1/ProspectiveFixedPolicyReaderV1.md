# Bounded read-only reader for the sealed prospective window

2026-10-18. Companion to ProspectiveFixedPolicyEvidenceV1.md; original sealed
window, source policy and authority are unchanged. NOT an economic root fix.

Durable cold code:
`data_lake/research/successor_prospective_evidence_20261018_v1/reader_code/`.
Run after or during the fixed window with a NEW output name, for example:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 /mnt/SlotEng/Project/trading/data_lake/research/successor_prospective_evidence_20261018_v1/reader_code/read_successor_prospective_evidence_20261018.py --output /tmp/successor_prospective_reader_20261018/report_20261026_v1.json
```

The script is a one-shot, NOT a running job, cron or daemon. Import paths resolve
relative to its own cold code directory, not a temporary staging dependency.
No command may overwrite an existing report. No V4/UI/config imports are modified.
No API/Collector call, trading mutation or automatic promotion/shutdown exists.

Before window start: fresh consumer status and pinned policy checks ONLY; no
ledger, attempt or canonical result reads, no historical PnL presented as forward
performance. Other phases read existing SQLite databases in URI mode=ro with
query_only=ON and bounded read transactions; canonical is a DB-produced snapshot,
not raw JSONL history. Limits per ledger:20,000rows,32MiB payload,5s SQL/read
deadline; reservation row256KiB/attempt row64KiB; canonical16MiB. Exceeding a
budget FAILS instead of silently truncating. No entire source archive scan.

Primary membership uses actual exchange entry time in the sealed half-open
window. Source-close, intent and attempt-start cohorts remain distinct. An
attempt without a reservation is NOT automatically a trade or a proved lost
record: databases are read separately, so race/coverage uncertainty is retained.
Attempt records with unknown start time are not dated by their finish time.
Full source opportunity coverage remains UNKNOWN in this reservation/attempt
reader; its source count is explicitly only source decisions with reservations.

Closed quantity, signed quote cash and fees must reconcile. Manual/unrecognized
exit identity remains visible while actual cash is retained; clean eligibility
is never rewritten. Open/unresolved/cash-invalid records remain in denominators,
without zero or invented final PnL. Later exits are right-censored at the fixed
reporting cutoff. Funding lacking a usable as-of/finality is not zero-imputed.
Day/side/payoff/initial-stop-R diagnostics are not account NAV/ROI or IID samples.
Subtotal realized cash is labelled a subtotal, not entire cohort performance.

Verification:13new local/NAS tests include the actual SQLite-reader branch on
temporary fixture databases and exact before/after database/snapshot hashes;
combined35local regressions include the prior22 forensic controls. Historical
fixture is ONLY arithmetic/integration proof, not new strategy evidence. Live
preflight is separately preserved with its phase/read counts and policy pins.
The post-window SQL path is fixture-tested; no future results are invented now.
One Windows fixture initially left a SQLite connection open during cleanup;
explicit closing/commit fixed the TEST fixture. Not a live trading database bug.

No threshold search or statistical success threshold was introduced. Existing
research limitations remain: unproved economic cause/edge, potentially censored
positions and incomplete source opportunity coverage. Current goal remains OPEN.
