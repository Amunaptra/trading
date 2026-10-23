# ADR-CPC-EXPLOSION-V2-EXPERIMENT-MATRIX-007

Status: IMPLEMENTED AND OBSERVING (2026-09-29). Authority: NONE. Economic validation: NONE; current verdict: NO_WINNER.
Extends: `ADR-CPC-EXPLOSION-TARGET-PATH-006` (additive; nothing in ADR-005 or
ADR-006 is changed). Author: Claude (Sonnet 5), design review with the
operator. Revised to incorporate every required correction from
`ADR-CPC-EXPLOSION-V2-EXPERIMENT-MATRIX-007-CODEX-REVIEW.md` (all ten points
accepted; see "Codex review disposition" at the end). Independent
implementation/deployment sequencing by Codex.

## Decision

Add a small, pre-registered, versioned **experiment matrix** on top of the
existing zero-authority V2 cohort evaluator (`cpc_explosion_v2_cohort.py`),
without modifying that evaluator or V1 in any way. The matrix re-evaluates
the same already-frozen V1 target-path hypotheses/outcomes under three fixed
parameter candidates, each with its own `experiment_id`, own immutable
`activation_cutoff_ms`, own `config_sha256`, and own output file. It makes
zero additional network requests, of any kind, under any candidate count,
because it only re-reads ledgers V1 already wrote.

This ADR does not authorize promotion of anything to CPC/V4. It defines how
a small number of honest, pre-registered variants can be evaluated side by
side, per role and per direction, without data mining, without touching V1
or the existing single-cohort evaluator, and without retroactively rewriting
forward evidence.

## Defect in the live evaluator, and how this ADR resolves it without touching it

`cpc_explosion_v2_cohort.py::summarize/_finish` computes only point estimates
— `target_first_rate`, `gross_expectancy_r`, `cost_stress_expectancy_r` — for
every cohort bucket, with no confidence interval and no chronological-block
stability signal. The separate one-off audit
(`research_lab/scripts/analyze_cpc_explosion_target_paths_v1.py`) already
computes a Wilson interval, a decision-boundary-clustered bootstrap 95% CI,
and a six-block chronological split, and using them found that the
evaluator's own "cleanest reproducible slice" (`EXTENDED` role,
`risk_bps >= 40`) has a cluster-bootstrap interval that crosses zero and is
negative in 3 of 6 chronological blocks. That caveat exists only in a
manually generated markdown report; it is **not** present in the artifact
that the live `/telemetry` panel refreshes every five minutes. Today, an
operator looking at the live V2 panel sees `+0.2727R` gross / `+0.0833R`
stressed for that cohort with no attached uncertainty or stability signal.

Codex review point 8 requires that V1 and the current single-cohort V2
evaluator remain immutable — no code, schema or file belonging to
`cpc_explosion_v2_cohort.py` is changed by this ADR, additively or otherwise.
**Resolution:** the CI/stability defect is corrected by delivering the same
missing fields through the new matrix's `v2_c0_baseline` candidate, whose
parameters are byte-identical to the live single-cohort config
(`minimum_risk_bps=40`, `cost_stress_total_bps=10`,
`activation_cutoff_ms=1790555639610`). `v2_c0_baseline`'s own output file
carries the Wilson interval, the cluster-bootstrap CI, and the six-block
stability split that the deployed evaluator lacks, without adding a single
line of code to `cpc_explosion_v2_cohort.py` or changing its output shape.
The two evaluators are intentionally redundant in what they measure; only
the new one carries uncertainty.

Secondary note, not a runtime defect: the one-off audit script's
`balanced_v2_hypothesis` rule chains five thresholds (`extension_atr<4`,
`score<0.85`, `price_score∈[0.45,0.85)`, `volume_score>=0.8`) that were
evidently tuned against this one historical sample. It carries no authority
(the script is not scheduled), but it is not carried forward as a candidate
or a template in this ADR's matrix; it remains historical audit evidence
only.

## Zero-network / zero-authority boundary (unchanged from ADR-005/006, restated for this lane)

Every module and output added by this ADR:

- makes no HTTP, socket or exchange call of any kind, at any candidate count;
  it only calls the existing `_read_unique()` reader against the two already-
  frozen V1 ledgers (`data_lake/research/cpc_explosion_target_path_v1/hypotheses/`,
  `.../outcomes/`), which are read **once** per run and reused in memory
  across all three candidates;
- never creates, edits or reads a CPC candidate/pool, V4 intent/plan/order,
  reservation or journal; never changes sizing or a gate; is never read by
  CPC, V4 or the Collector; never touches Collector code/config/services;
- never modifies V1 (`cpc_explosion_target_path.py` and its ledgers/config)
  or the existing single-cohort V2 evaluator (`cpc_explosion_v2_cohort.py`,
  its config, its output file, its API route, its UI panel) — both remain
  byte-for-byte as deployed;
- stamps every output record and API field with
  `runtime_authority=NONE`, `execution_authority=NONE`,
  `eligible_for_execution=false`, `research_only=true`,
  `additional_exchange_requests=0`, `network_access=NONE`,
  `new_bbo_requests=0`, `new_kline_requests=0` — as constants the API forces,
  never as fields copied and trusted from the source file (same pattern as
  `cpc_explosion_v2_payload()`);
- is enforced by a source-scan test asserting the new modules import nothing
  from CPC/V4/Collector/exchange/`socket`/`http` paths, plus a runtime test
  that monkeypatches `socket.socket` to raise and proves a full three-
  candidate run still completes (mirrors the existing
  `test_run_has_no_network_and_preserves_forward_boundary`), plus a byte-
  identity test proving `cpc_explosion_v2_cohort.py`'s own output file and
  source hash are unchanged after a matrix run.

Promotion of any candidate to execution input is explicitly out of scope for
this ADR and is never triggered automatically; see "Selection is a label,
not an action" below.

## What is allowed to vary, and what is not

V1 (`cpc_explosion_target_path.py`) freezes one immutable geometry
(`ATR1_STOP_2R_TARGET_4H_V1`), one entry rule and one episode-identity rule,
append-only, first-write-wins. It is not touched by this ADR.

V2 sits strictly downstream of V1 and may only vary **classification-time**
parameters applied to fields V1 already stamped on a terminal hypothesis/
outcome record:

- `minimum_risk_bps` (floor on `risk.r_distance / entry.price` in bps)
- `cost_stress_total_bps` (a post-hoc scalar subtracted from
  `realized_r_gross` via `gross - cost_bps / risk_bps`; pure arithmetic on
  already-recorded numbers, not a re-simulation of the path)
- `activation_cutoff_ms`, set once per candidate at candidate creation and
  never moved earlier (below)

**Explicitly not variable in V2, for any candidate:** the stop/target
R-multiples, the horizon, or the entry rule. V1 does not persist the full
bar-by-bar path — only checkpoints, `mfe_r`/`mae_r` to resolution, and the
single resolving bar — so an alternate geometry cannot be reliably
reconstructed from the aggregates (the same reason V1 itself refuses to guess
intrabar ordering). A different geometry requires a new V1-style ledger lane
and its own causality ADR; it is out of scope here.

**`FRESH` and `EXTENDED` are mandatory role slices computed inside every
candidate, not separate candidates.** `MATURE` is computed alongside every
candidate as a fixed negative control, never a candidate and never eligible
for a winning label. (Correction from the initial draft, which proposed
`v2_c3_extended_only` / `v2_c4_fresh_only` as separate candidate ids —
removed; that view is already produced as the per-role breakdown inside each
of the three true candidates below.)

## Pre-registered candidate matrix (three true candidates)

| `experiment_id` | `minimum_risk_bps` | `cost_stress_total_bps` | `activation_cutoff_ms` |
|---|---|---|---|
| `v2_c0_baseline` | 40 | 10 | `1790555639610` (existing, unchanged) |
| `v2_c1_risk_floor_50` | 50 | 10 | new, immutable, set at this candidate's deployment moment |
| `v2_c2_cost_stress_15` | 40 | 15 | new, immutable, set at this candidate's deployment moment |

Each candidate changes exactly one axis from baseline. No candidate invents a
threshold that was not already either the live default or a number the
existing audit already computed on this same historical sample before any
promotion claim was made (`v2_c1`'s 50 bps floor matches the audit's
`non_mature_risk_50`/`cost_viable_50`; `v2_c2`'s 15 bps is a pre-declared
harsher stress bump, not tuned to look better).

`v2_c1` and `v2_c2` each get their **own** `activation_cutoff_ms`, stamped at
the moment that candidate's config is deployed — not a reuse of the baseline
cutoff. Rows with `decision_time` before a candidate's own cutoff are
`HISTORICAL_DIAGNOSTIC` for that candidate and can never satisfy its forward
gates, exactly as `v2_c0_baseline` already treats pre-activation rows under
ADR-006.

Each candidate's parameter block is hashed with the existing canonical
`sha256(json.dumps(params, sort_keys=True, separators=(",", ":")))` scheme to
produce its own `config_sha256`.

### Matrix governance (freeze rule)

The matrix is frozen once these three candidates are activated. Adding a
fourth candidate requires a new `experiment_id` and a new manifest version;
it is never inserted by editing an existing entry. An existing candidate's
threshold or cutoff is never retuned in place, and a candidate that fails its
gates (a "loser") is never deleted from the manifest or its output history —
it keeps producing its own file, forever, at `NO_WINNER`, exactly like any
other candidate. This prevents the manifest itself from becoming a
survivorship-biased view over time.

## Metrics computed per candidate x role x direction

For `FRESH` and `EXTENDED` (mandatory slices), for `long`, `short`, and `all`
(pooled) directions, and separately for the fixed `MATURE` negative control:

- `n` (decided) and `decision_boundaries` (distinct 5-minute clusters — avoids
  pseudo-replication across symbols that trigger on the same boundary; logic
  already exists in `cpc_explosion_v2_cohort.py::_finish`)
- `target_first_rate` with a Wilson 95% interval — **descriptive only, not a
  selection gate**
- `gross_expectancy_r`
- `cost_stress_expectancy_r` at the candidate's own `cost_stress_total_bps`,
  restricted to cost-ready decided rows (`risk_bps is not None and
  risk_bps > 0`), with a decision-boundary-clustered bootstrap 95% interval
- a fixed **six**-block chronological stability split over cost-ready decided
  rows, reporting how many of the six blocks are negative
- the `long`/`short` split, reported for context; `all` (pooled) is always
  diagnostic-only and never eligible for a winning label (below)

## Selection gates ("winner" is a label, not an action)

Selection is evaluated **per (candidate, role, direction) tuple**, for
`role ∈ {FRESH, EXTENDED}` and `direction ∈ {long, short}` only. The pooled
`all` direction and the `MATURE` role are always diagnostic-only and can
never be marked a winner.

A `(candidate, role, direction)` tuple is marked `CANDIDATE_PASSES_GATES`
only if **all** of the following hold, computed over that candidate's own
`FORWARD_FROZEN` rows (`decision_time >= that candidate's own
activation_cutoff_ms`) and restricted to cost-ready decided rows:

1. At least **150 independent decision boundaries** among the cost-ready
   decided rows in that slice.
2. A forward span of at least **30 x 24 = 720 hours**, measured as the last
   qualifying decision boundary minus the first qualifying decision boundary
   in that candidate's forward-frozen window.
3. Exactly **six** chronological boundary blocks are computed over the
   qualifying rows (equal-count boundary partition, matching the existing
   `time_blocks()` shape); **at most one** of the six has a negative mean
   cost-stress E[R].
4. A **95% decision-boundary-clustered bootstrap** confidence interval for
   cost-stress E[R] is **strictly greater than zero**. The bootstrap uses
   **2,000 resamples** and a **deterministic seed derived from
   `(experiment_id, config_sha256, role, direction)`** (e.g. the first 8 hex
   bytes of `sha256(f"{experiment_id}:{config_sha256}:{role}:{direction}")`
   interpreted as an integer), so repeated runs over the same frozen data
   reproduce the identical interval, and different slices never share a seed.

If a tuple's gates are not all met, it is `NO_WINNER`, which is the expected
and acceptable output at current sample sizes. Long and Short diverging in
sign (already observed on current evidence) is reported alongside both
slices' results but **does not disqualify** a direction-specific slice that
independently passes its own gates — pooling into `all` would hide exactly
that divergence, which is why `all` is diagnostic-only rather than a
selection target.

`CANDIDATE_PASSES_GATES` is a labeled field inside that tuple's own read-model
JSON. It is never a config write, never a CPC/V4 wiring change, and never
triggers any automatic action. Any promotion beyond telemetry requires a
separate operator decision and a separate ADR, exactly as ADR-005 and ADR-006
already require.

## Architecture: side-by-side outputs, no duplicate requests

The "no duplicate Binance request" constraint is structurally free here: V2
already makes zero network calls of any kind (`additional_exchange_requests=0`,
enforced by the existing socket-block test), so three candidates cost
nothing in network terms by construction. The only real design question is
not re-parsing the ledgers three times and not letting candidates' outputs
collide.

```
V1 ledgers (already frozen, read-only, untouched)
  hypotheses/date=*.jsonl, outcomes/date=*.jsonl
        │  (read once, _read_unique, no network)
        ▼
cpc_explosion_v2_experiment_matrix.py
        │  loads research_lab/config/cpc_explosion_v2_experiments_v1.json
        │  loops the 3 frozen candidates, calls the existing
        │  summarize()/classify() against the SAME in-memory rows,
        │  then attaches Wilson/bootstrap/six-block stability fields
        ▼
research_lab/runtime/cpc_explosion_v2_experiments/
  v2_c0_baseline_latest.json          (<= 256 KB, bounded rows, same guard as existing read models)
  v2_c1_risk_floor_50_latest.json
  v2_c2_cost_stress_15_latest.json
  index_latest.json                   (experiment_id -> config_sha256, activation_cutoff_ms, health_state; bounded to 3 entries)
```

**Output layout: fully separate files, approved.** The new matrix module
writes only its own new per-candidate files and its own new bounded index
file. `cpc_explosion_v2_cohort.py`,
`research_lab/runtime/cpc_explosion_v2_cohort_latest.json`,
`/api/cpc/explosion/v2` and its UI panel are not modified, not repurposed as
a candidate, and not merged into the matrix's schema.

Each candidate's file is written with the same atomic temp-file + fsync +
`os.replace` pattern already in `cpc_explosion_v2_cohort.py::_atomic_write`,
runtime-bounded the same way existing EXPLOSION read models are (row/size
caps, atomic replace), so a crash mid-run cannot corrupt or partially
overwrite a candidate's own file, and cannot affect any other candidate's
file or the pre-existing single-cohort output.

## Failure modes

| Failure | Behaviour |
|---|---|
| Manifest missing/malformed | matrix run is a no-op, `NOT_CONFIGURED`; existing single-cohort evaluator and V1 are unaffected |
| One candidate's params invalid | that candidate's file records `health_state=DEGRADED` with a reason; other candidates still write normally in the same run |
| Ledger read fails/partial | same behavior as the existing evaluator (torn tail isolated, not fatal); all candidates see the same (possibly reduced) row set, so no candidate is silently more complete than another |
| Crash mid-run | atomic per-file writes mean any already-written candidate file is valid; unwritten candidates are simply stale until the next 5-minute boundary |
| Candidate manifest edited to change an existing id's params or cutoff | rejected at load time; a changed threshold/cutoff must arrive as a new `experiment_id`, and the failing entry's file is never deleted |

## Promotion criteria

Unchanged from ADR-005/006, plus the boundary-count/span/block/bootstrap
gates above. This ADR adds no new promotion pathway; it only makes the
pre-registration and gate-checking explicit and automatic as a label. Any
promotion beyond telemetry still requires: a costed replay with measured
spread/slippage/fees/funding, comparison against the structural CPC stop,
independent Codex review, and a separate operator decision and ADR.

## Rollback

- Soft: omit `research_lab/config/cpc_explosion_v2_experiments_v1.json` or set
  a top-level `"enabled": false`; the matrix runner becomes a no-op. V1, the
  existing single-cohort evaluator, CPC, V4 and Collector are unaffected
  because they were never modified.
- Hard: remove the new timer/service, the new module, and the new API route/
  UI section. There is nothing to restore in `cpc_explosion_v2_cohort.py`
  because it was never changed.
- Data: `research_lab/runtime/cpc_explosion_v2_experiments/` may be kept or
  deleted; nothing outside this lane consumes it.

## What this ADR implements now vs. leaves unimplemented

**In scope for implementation (still not started as of this ADR; requires a
separate implementation pass and Codex review before any deployment):**
- shared pure-math module (`wilson`, `clustered_interval` with deterministic
  per-slice seeding, `time_blocks` fixed at six blocks — extracted from the
  audit script, behavior-preserving) consumed by the audit script and the new
  matrix module only; **not** imported into `cpc_explosion_v2_cohort.py`
- `cpc_explosion_v2_experiment_matrix.py`, its manifest (three candidates
  above), its runner, its systemd unit/timer (mirroring the existing one:
  `AF_UNIX`-restricted, `NoNewPrivileges`, `--enabled` flag, same 5-minute
  cadence, same host flock)
- new bounded read-only API route + UI section, **added only after the tests
  below pass**
- focused tests: manifest validation and frozen-cutoff monotonicity, per-
  candidate isolation, no-network proof, atomic multi-file write correctness,
  bounded file-size proof, selection-gate enforcement (150 boundaries / 720h
  span / six blocks / bootstrap CI / per-role-per-direction, `all` never
  eligible) on synthetic data, deterministic-seed reproducibility test (same
  inputs -> identical bootstrap interval across repeated runs; different
  slices -> different seeds), and a byte-identity test proving
  `cpc_explosion_v2_cohort.py` source and output are unchanged after a matrix
  run

**Explicitly out of scope, not to be implemented under this ADR:**
- any automatic promotion action — `CANDIDATE_PASSES_GATES` is a label only
- any new V1-side geometry/R-multiple/horizon variant
- any live TrueNAS deployment — stays local-only pending Codex review
- any change to `cpc_explosion_v2_cohort.py`, its config, its output schema,
  its API route or its UI panel
- any loop that widens a candidate's own thresholds or window based on what
  its own forward data shows
- deleting or retuning a candidate in place; a fourth candidate is a new
  manifest version, not an edit

## Codex review disposition

All ten points in
`ADR-CPC-EXPLOSION-V2-EXPERIMENT-MATRIX-007-CODEX-REVIEW.md` are accepted
and incorporated above with no open disagreement:

1. Accepted — `FRESH`/`EXTENDED` are mandatory slices inside every candidate;
   `v2_c3_extended_only`/`v2_c4_fresh_only` removed as separate candidates.
2. Accepted — matrix reduced to the three true candidates listed, `v2_c1`/
   `v2_c2` each get their own new immutable activation cutoff at deployment;
   their historical rows are diagnostic-only.
3. Accepted — selection is per role x direction; `all`/pooled is diagnostic
   only; opposite Long/Short signs are reported, not disqualifying.
4. Accepted — gates use cost-ready decided boundaries only: >=150 boundaries,
   >=720h forward span, exactly six chronological blocks, at most one
   negative.
5. Accepted — bootstrap is 2,000 resamples with a seed deterministically
   derived from `(experiment_id, config_sha256, role, direction)`.
6. Accepted — the gate is the 95% clustered-bootstrap CI on cost-stressed
   E[R] strictly above zero; Wilson 95% is descriptive only.
7. Accepted — matrix frozen after activation; a new candidate is a new
   version/config entry; no in-place retune, no deleting a loser.
8. Accepted — V1 and `cpc_explosion_v2_cohort.py` remain fully immutable; the
   CI/stability defect fix is delivered through `v2_c0_baseline`'s own
   output instead of modifying the existing evaluator (see "Defect in the
   live evaluator" above).
9. Accepted — atomic, runtime-bounded writes; separate candidate files plus
   a bounded aggregate UI index.
10. Accepted — UI gets an additive experiment table only after tests pass;
    no automatic promotion or execution/config mutation.

No point is disputed. Implementation proceeds against this revised ADR once
Codex confirms it reflects the review correctly.
