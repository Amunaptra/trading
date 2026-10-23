# OI destruction measurement: bounded as-of receipt-time correction (V2)

Date: 2026-09-07. Status: `DEPLOYED_RESEARCH_ONLY`. Runtime authority
unchanged: `NONE`. This note documents a code-level correction only; it
grants no new deploy, backtest, or execution authority.

## Scope

`research_lab/alpha_program_v1/oi_destruction_measurement_v1.py` and its unit
tests only, plus documentation. Claude authored two patches as text because
its session lacked write/execute tools; Codex applied and independently
tested them. No other runtime module, service, config, or raw data was
touched. No live/TrueNAS deploy or strategy backtest was performed.

## Root cause

Confirmed independently in `docs/ops/STRATEGY_REVIEW_20260907.md` (finding
1) and `docs/ops/STRATEGY_ENGINEERING_DISCUSSION_20260907.md`: the module
already recorded each raw OI observation's `received_at_ms`, but
`index_oi_by_exact_timestamp` never used it, and `measure_oi_destruction`
unconditionally set `knowledge_time = bin_end_ms`. Production capture shows
OI observations routinely arrive after their own `period_end_ms` (median
~109s, max ~541s latency, sampled 2026-09-06). A report could therefore
claim a bin's OI evidence was knowable at bin close when it was not yet
received at all.

## What changed (schema V1 -> V2)

- `index_oi_by_exact_timestamp` now requires an explicit `as_of_ms` cutoff.
  Every candidate row is filtered by receipt time *before* any
  duplicate/conflict decision: missing/invalid `received_at_ms`, or
  `received_at_ms > as_of_ms`, excludes the row outright. A later report
  re-run at a larger `as_of_ms` can newly include a row; an earlier report's
  as-of view can never be retroactively changed by a late arrival.
- Among as-of-valid rows sharing one exact key: identical values resolve
  deterministically to the earliest valid receipt (tie-broken by source
  hash, independent of input file order). Two or more distinct values make
  that key a sticky conflict -- computed over the whole as-of-filtered set,
  so a later same-value receipt can never clear a conflict already
  established by other receipts.
- Receipt-timestamp parsing is strict: `bool` is rejected (despite being an
  `int` subclass in Python), a fractional float is rejected rather than
  truncated, and non-finite/negative/non-numeric values are rejected. All
  rejections fail closed and never raise.
- `_exact_reference` adds `UNAVAILABLE_MISSING_RECEIPT_TIMESTAMP`: a
  reference whose stored value looks clean but whose receipt time is
  missing or invalid is never reported as usable.
- `measure_oi_destruction.knowledge_time` is
  `max(bin_end_ms, pre_received_at_ms, post_received_at_ms)` **only when
  `valid` is `True`**; otherwise it is `None`. A measurement can never be
  both `valid: true` and carry an unknown/fabricated knowledge time.
- `pre_oi`/`post_oi` now include `received_at_ms`, and the identity dict
  behind `observation_sha256` includes `schema_version`,
  `pre_received_at_ms`, and `post_received_at_ms` -- receipt is preserved in
  both the reference and the hash.
- `SCHEMA_VERSION` bumped `OIDestructionMeasurementV1` -> `...V2` to signal
  the semantics change explicitly. A repo-wide search confirmed no other
  module references the old literal string.

## Explicitly unchanged

Exact-period-key lookup (never nearest-neighbor/forward-filled), the
dollar-value (`sum_open_interest_value`) meaning, the event-bin
coverage/liquidation-chain-integrity gate on `valid`, the frozen 30-day /
2,880-bin warmup and tail-rank policy, `runtime_authority=NONE`, and the
absence of any classification/threshold/order field in the output.

## Explicit non-claim

`knowledge_time` covers only the OI reference pair used by this
measurement. It does not certify that the event bin's own connection
coverage or liquidation-event receipt was knowable at the same time -- that
is a separate check (`liquidation_bin_aggregator_v1`) not modified here.
This fix does not make the full measurement chain "causal" end-to-end by
itself.

## Consumer review

`execution_layer_v4/ui/app.py` (`research_overview_payload` /
`_bounded_symbol_rows`) is the only other reader of this report; it reads
`symbols` generically as a bounded list of the last N rows per symbol and
does not depend on `knowledge_time` semantics or the schema version string.
No other module imports `index_oi_by_exact_timestamp`,
`_exact_reference`, or `measure_oi_destruction`. No edits were made outside
the declared scope.

## Test evidence

Codex verification (2026-09-07): 27 Claude-authored tests plus 5 independent
review tests pass (32 total); module compile passes. Initial independent
tests caught malformed/fractional period keys and invalid as-of cutoffs;
Claude supplied the second patch, after which all 32 pass. Codex corrected
the broken-chain fixture to keep OI receipt metadata valid, so rejection
is demonstrably due to chain integrity rather than missing OI metadata.

Independent reproduction: with post receipt 1920000 and bin end 1800000,
cutoffs 1800000 and 1919999 return valid=false/knowledge_time=null; cutoff
1920000 returns valid=true/knowledge_time=1920000. Previously it reported
valid=true/knowledge_time=1800000 without any receipt cutoff.

UI test could not import locally because Python313 lacks Flask. Static
consumer inspection does not substitute for a passing UI test. The four
neighbor suites (chain reader, bin aggregation, readiness, stabilization)
passed 68 tests in 124.444 seconds. Local total: 100 passing tests.

Module SHA-256:
`10e1d65c6f97d1ee448c10558e321e5c4f73fc85d05bf44f3be7f15e1d3b8152`.
Pre-edit local source/test backup:
`C:/Users/stech-pc2/AppData/Local/Temp/oi-review-0f5d506f861748a09e7dbdd6d226be7a`.
This is a local recovery copy, not a live deployment backup.

### Claude handoff before Codex verification

Focused local tests were authored (not executed in this session -- see
`research_lab/alpha_program_v1/tests/test_oi_destruction_measurement_v1.py`)
covering: as-of cutoff inclusion/exclusion at the exact boundary, missing/
invalid/non-truncating receipt timestamps, future conflicting duplicates,
same-value duplicates resolved deterministically regardless of arrival
order, sticky conflicts, late-post and later-pre receipt knowledge-time
ordering, receipt preservation in references, and one
`build_oi_destruction_report`-level as-of integration test. Codex is
expected to run
`python -m unittest research_lab.alpha_program_v1.tests.test_oi_destruction_measurement_v1 -v`
independently and report results.

## Residual risks

- Local OI tests pass, but live TrueNAS verification and deploy remain undone.
- Real production OI rows (via `normalize_oi_row`) always carry
  `received_at_ms`. Their receipt fields are expected to satisfy the type
  contract, but historical as-of results intentionally change when receipt
  is later than the cutoff; this has not been checked against a real
  TrueNAS data sample in this implementation turn.
- The event-bin coverage/liquidation-chain receipt-time question (is the
  *coverage/event* evidence itself knowable by `as_of_ms`?) is explicitly
  out of scope and unresolved; only the OI reference pair's knowability was
  addressed here.
- `SCHEMA_VERSION` bump is a breaking output-shape signal for any future
  consumer that pattern-matches the literal string; none currently exist,
  but this should be re-checked if a new consumer is added before this is
  deployed.

## Deployment verification (supersedes local-only status above)

2026-09-07: Deployed on TrueNAS without restart. Local 100 tests pass;
remote OI + UI 43 tests pass. Real report has 64 rows, 57 valid and
7 unavailable, with zero receipt-time violations in valid rows.
See canonical changelog entry OI_CAUSAL_V2_DEPLOYED_VERIFIED for exact
hashes, rollback paths and the initial premature-extraction incident.
Nomic indexing remains pending. Full event/coverage causality is not certified.
