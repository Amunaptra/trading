# ADR-CPC-EXPLOSION-TARGET-PATH-006

Status: LOCAL IMPLEMENTATION, NOT DEPLOYED. Authority: NONE. Economic validation: NONE.
Extends: `ADR-CPC-EXPLOSION-TELEMETRY-005` (additive; nothing in ADR-005 is changed).
Author: Claude (Sonnet 5), implementation engineer. Independent review and deployment by Codex.

## Decision

Add a forward-only, zero-authority **target-path lane** beside the EXPLOSION
observation lane. For each *independent explosion episode* it freezes one
immutable research hypothesis (entry, 1R stop, 2R target, 4h horizon) and then
tracks the price path on closed Binance public 1m bars to answer a narrower,
honest question: among the **observed full 1m bars after the entry-containing
partial minute**, was target or stop observed first, were both inside one bar,
or was neither observed through the last full bar? It does not claim an
absolute first hit across the blind prefix or suffix.

It is research evidence only. It is never a CPC candidate, an intent, a plan, an
order, a sizing input or a gate, and it must never become an execution input.
Every record and every API/UI field carries `runtime_authority=NONE`,
`execution_authority=NONE`, `eligible_for_execution=false`, `chase_permission=NONE`,
`economic_validation=NONE`, `research_only=true`, `gross_only=true`,
`costs_proven=false`. The API projection forces these labels as constants; it does
not copy them from the file.

## Why the existing outcomes are not target proofs

ADR-005 forward outcomes (5m/15m/1h/4h return, MFE/MAE) are measured from
`decision_time`, the close of the trigger bar, from the reference close. An
observation only becomes known later (bars are read after the settle margin, the
score is computed and persisted 10 s to 2 minutes after the close). Nobody could
have entered at that reference price, and a level "hit" inside the known-late
window is not achievable. Those outcomes stay exactly as they are (they remain
useful as an aggregate move statistic); the target-path lane starts causally from
the knowledge time and an observed BBO instead.

## Causal timeline

```
decision_time        close of the latest closed 5m bar            (bar data)
knowledge_cutoff_ms  the cycle read its inputs (bars, OI, hourly)  (input cutoff)
knowledge_ready_ms   observation publication completed honestly    (trigger becomes knowable)
entry BBO request    fresh public bulk bookTicker, requested_at_ms >= knowledge_ready_ms
entry_time_ms        received_at_ms of that response
first path bar       the first 1m bar whose OPEN is strictly after entry_time_ms
horizon_end_ms       entry_time_ms + 4h
```

* The entry BBO is fetched *after* the observation has actually been published
  and is rejected (`bbo_precedes_trigger_knowledge`) if
  `requested_at_ms < knowledge_ready_ms`. `knowledge_cutoff_ms` remains input
  provenance; it is not misrepresented as the later publication timestamp.
  The cycle's own bulk `bookTicker` (fetched before the knowledge cutoff) is
  therefore never used as an entry.
* Long enters at the ask, Short at the bid.
* The bar that contains `entry_time_ms` is excluded, always: its intra-minute
  ordering relative to the entry is unknowable. `blind_prefix_ms`
  (0 < x <= 60 000) records how much of the path start is not observed.
* Bars that are unclosed, not yet known at evaluation time (`close_time >
  known_at_ms`, or inside the 5 s settle margin) or past the horizon never enter.

## Episode identity

Identity is `symbol + direction + cohort`; `cohort` is `ELIGIBLE` for
`TRIGGERED` and `INELIGIBLE` for `TRIGGERED_INELIGIBLE`.

* The first tracked trigger with no same-key trigger in the last
  `quiet_reset_ms` (60 min, config) **opens** the episode and freezes one hypothesis.
* A later same-key trigger closer than `quiet_reset_ms` to the *latest* trigger of
  that episode **attaches** (a counter, no new hypothesis). The window slides: a
  symbol that keeps triggering stays one episode. A gap of at least
  `quiet_reset_ms` resets, so the next trigger opens a new episode.
* Opposite direction on the same symbol is an independent episode.
* `INELIGIBLE` triggers are their own cohort with their own episodes, hypotheses,
  counts and API/UI block. They are never added to the eligible numbers.
* Episodes are decided from *all* triggers of the cycle held in memory, not from the
  10-per-cycle raw observation ledger cap, so the cap cannot hide a trigger from
  the episode count. The raw observation ledger and its semantics are unchanged
  (a byte-identity regression test compares it with and without the new phase).

Only `opened` episodes freeze hypotheses, at most `caps.max_new_per_cycle` (40, of
which at most 20 ineligible) per boundary, eligible first then by score. An
episode deferred by a cap (or by the late-cycle guard below) leaves no record and
no event; if it is still triggering at a later boundary it opens then. This is the
one place where the "first trigger" can be delayed, and it is reported
(`episodes.deferred_by_cap`, `degraded_reasons`).

## Baseline research geometry (`ATR1_STOP_2R_TARGET_4H_V1`, config-driven)

```
R      = risk_atr_multiple (1.0) x extension.atr_prior of the opening observation
Long : entry = ask,  stop = entry - 1.0R, target = entry + 2.0R
Short: entry = bid,  stop = entry + 1.0R, target = entry - 2.0R
horizon = 4h from entry_time_ms
```

The prior ATR is the one already sealed in the observation (ATR14 measured strictly
before the impulse window). If direction, ATR, trigger knowledge time or the BBO
is not proven, or a level would be non-positive, the hypothesis is recorded as
`state=UNAVAILABLE` with `unavailable_reasons` and every geometry field null; a
`DATA_UNAVAILABLE` terminal outcome is written. A failure caused only by a
missing/stale entry BBO is different: the opening observation is sealed in the
append-only pending-entry ledger and retried at later 5m boundaries within the
configured attempt/grace cap. The episode is not silently spent on a transient
quote failure. Permanent evidence failures still terminate immediately.

The immutable record (`CPCExplosionTargetHypothesisV2`) stamps: side/entry basis,
entry price and time, BBO (bid, ask, spread bp, requested/received time, exchange
update time, age and age state, source), ATR and R, stop, target, first path bar,
horizon end, unobserved prefix, opening observation summary (id, decision time,
knowledge cutoff, trigger status, score, eligibility, `late_entry_risk`),
`geometry_version`, `config_sha256` (this lane) and `observation_config_sha256`,
and all quality states (`atr`, `bbo`, `bbo_age`, `timestamps`, `entry_spread`,
`geometry`, `cohort_eligibility`). `entry_spread` above the 20 bp ceiling is
flagged, not hidden or dropped.

## Path evaluation and outcome states

Bars are walked in order from the first post-entry bar and only while contiguous.

* Long: target touched when `high >= target`, stop touched when `low <= stop`.
  Short mirrors. Touches are inclusive; a bar gapping through a level counts.
* A bar that touches both levels is `AMBIGUOUS_SAME_BAR`. Ordering inside a 1m
  candle is never guessed.
* The first resolving **observed full bar** ends the walk. The state is
  `OBSERVED_STOP_FIRST_AFTER_PREFIX` or
  `OBSERVED_TARGET_FIRST_AFTER_PREFIX`; neither name claims what happened in
  the unobserved entry-containing partial minute.
* A gap or an invalid/conflicting bar *before* any touch stops the walk: the path is
  `PENDING` (`bars_gap` / `bars_invalid` / `bars_conflicting` / `awaiting_bars`).
  A later touch is never credited across a gap. A gap after the touch is irrelevant.

Terminal states (`CPCExplosionTargetOutcomeV2`, one per hypothesis, append-only,
first-write-wins): `OBSERVED_TARGET_FIRST_AFTER_PREFIX`,
`OBSERVED_STOP_FIRST_AFTER_PREFIX`, `AMBIGUOUS_SAME_BAR`,
`OBSERVED_NEITHER_THROUGH_LAST_FULL_BAR` (all observable full bars through the
horizon were contiguous and no touch was observed),
`EXPIRED_INCOMPLETE` (still incomplete `expire_after_ms` = 12h after the horizon;
reason includes the last fetch error) and `DATA_UNAVAILABLE`. While non-terminal a
hypothesis is `OPEN` (`OPEN_OVERDUE` in the read model after 30 min past horizon).
Complete data found after an outage still finalises (the path is deterministic
history and the hypothesis was frozen earlier); `known_at_ms` records honestly
when the outcome became publishable.

Recorded: first-observed-hit level and bar close,
`observed_hit_offset_ms` as a `{min,max}` interval (hit bar open/close minus
entry, because the hit is somewhere inside that bar), `realized_r_gross`
(+2.0 / -1.0 / null when ambiguous or unresolved),
`mark_r_gross_at_last_full_bar` (for observed-neither), `mfe_r` / `mae_r`
through resolution, and 5m/15m/1h/4h checkpoints. Checkpoint states are `OPEN` (with
`mark_r`), the resolved state (with `realized_r`) or `INCOMPLETE`; a 2R hit at 70 min
is `OPEN` at the 1h checkpoint, so it is never counted as a 1h win.

MFE/MAE rule: a resolving bar's favourable extreme is not credited beyond the
resolving level (its ordering is unprovable); its adverse extreme *is* included
(conservative).

## Data flow, ledgers, schemas

```
cycle observations (memory) -> assign_episodes -> fresh bulk bookTicker -> hypothesis (frozen)
     -> public 1m klines per open hypothesis -> terminal outcome -> bounded read model
```

| Path | Content |
|---|---|
| `data_lake/research/cpc_explosion_target_path_v1/episodes/date=*.jsonl` | `CPCExplosionTargetEpisodeEventV1`, one row per trigger (OPENED / ATTACHED), key `event_id` |
| `.../hypotheses/date=*.jsonl` | `CPCExplosionTargetHypothesisV2`, key `hypothesis_id` (= hash of the episode) |
| `.../pending_entries/date=*.jsonl` | `CPCExplosionTargetPendingEntryV1`, bounded retry evidence for transient BBO failure |
| `.../outcomes/date=*.jsonl` | `CPCExplosionTargetOutcomeV2`, key `hypothesis_id` |
| `research_lab/runtime/cpc_explosion_target_path_latest.json` | `CPCExplosionTargetPathLatestV2`, atomic, bounded (40 rows, summary over 7 days, <256 KB guard) |
| `research_lab/config/cpc_explosion_target_path_v1.json` | `CPCExplosionTargetPathConfigV1` with its own `config_sha256`; `enabled` switch |

Partitioning is by UTC date of the opening decision time for all three ledgers.
Ledgers are append-only, fsync'd and first-write-wins; a torn tail is isolated. All
state (open episode, pending entry, open hypothesis) is derived from append-only
ledgers. A hypothesis or pending record written before its `OPENED` event is
repaired on the next cycle from deterministic identity; an `UNAVAILABLE`
hypothesis missing its outcome is repaired likewise. A crash cannot silently
consume an episode or create a duplicate. The existing observation/outcome schemas
(`CPCExplosionObservationV1`, `CPCExplosionOutcomeV1`), config and read-model are
untouched; the new lane has its own config file so it cannot change the ADR-005
`config_sha256` stamped on observations.

## Network budget and the 5-minute cron + 270 s watchdog

The phase runs at the end of the existing cycle, after the observations and the
old forward outcomes. Public anonymous GETs only.

* One bulk `bookTicker` (weight 5) only when at least one *new* hypothesis must be
  frozen; 2 attempts, 5 s timeout, 0.5 s backoff, 418/429 never retried and latched.
* One 1m klines request **per open hypothesis** per cycle
  (`startTime = first_bar_open`, `endTime = horizon_end`, `limit <= 240`, weight 2),
  capped at `max_requests_per_cycle = 120`, 32 workers, 0.05 s pacing (<= 20 req/s),
  5 s timeout, 45 s phase deadline. Overdue hypotheses are polled first, then a
  per-boundary rotation, so a backlog delays but never starves. `poll_every_cycles`
  can stagger polling (default 1).
* Load per cycle (documented Binance weights, not measured from this host): at most
  120 x 2 + 5 = 245 weight from this lane, on top of ~640 from ADR-005; about 180
  weight/min averaged, well under the 2 400/min assumption. Worst-case makespan for
  the planned 100 (and the cap 120) open hypotheses with every request running to
  the timeout: `max(ceil(120/32) x 5, 119 x 0.05 + 5) = 20 s <= 0.8 x 45 s`.
  `load_config` rejects any config that violates the deadline, the weight budget or
  the watchdog contract below.
* Watchdog: a phase step may only start within `phase_start_deadline_seconds` (200 s)
  of the cycle start; otherwise it is deferred to the next boundary
  (`phase_deferred_cycle_late` / `tracking_deferred_cycle_late`). 200 s + worst step
  (45 s) = 245 s <= 270 s - 15 s, so this lane cannot make the cron outlive
  `timeout 270s`. A kill mid-phase is safe: every append is atomic and idempotent.
* Restart safety: hypothesis ids, event ids and outcome ids are deterministic;
  reruns and lost status files cannot duplicate or rewrite anything, and a known
  episode never triggers another BBO fetch.

## Failure modes

| Failure | Behaviour |
|---|---|
| Internet loss at freeze | transient BBO failure -> `PENDING_ENTRY`, retry at a later boundary within attempt/grace cap; exhaustion -> `UNAVAILABLE` + `DATA_UNAVAILABLE`; prior records untouched |
| Internet loss while tracking | per-request transport errors counted in `tracking.fetch_errors`, job DEGRADED, no outcome guessed; next boundary retries and self-recovers to HEALTHY |
| Outage longer than horizon + 12h | `EXPIRED_INCOMPLETE`, reason `fetch_error:<error>`, never counted as path-observed |
| Data returns after expiry window is not yet reached | outcome finalises with a later honest `known_at_ms` |
| 418/429 | shared latch, remaining requests `rate_limited`, DEGRADED, boundary not retried |
| Phase deadline / request cap | unpolled hypotheses stay open (`backlog`), DEGRADED, rotated next boundary |
| Cap or late cycle at freeze | episode deferred, unrecorded, reported |
| Torn ledger tail / crash between writes | isolated; deterministic re-derivation, repair pass |
| Target config missing | phase is a no-op (`NOT_CONFIGURED`); malformed config -> `target_path:<Error>` in the main status errors (DEGRADED) but the observation lane is unaffected |
| `enabled=false` | only a `DISABLED` marker in the latest file |

## API / UI

`GET /api/cpc/explosion/targets` (GET-only, no-store) is a separate bounded
allowlisted projection of the one latest file; the existing `/api/cpc/explosion`
payload is unchanged and the main V4 page does not load it. `/telemetry` gets one
new panel, "Patlama Hedef Yolu", in its own fetch (`Promise.allSettled`, failure
isolated): job health, episodes, attached triggers, pending entries, path-observed,
`OBSERVED_TARGET_FIRST_AFTER_PREFIX`, `OBSERVED_STOP_FIRST_AFTER_PREFIX`,
AMBIGUOUS, OPEN / observed-neither-through-last-full-bar, unavailable, the
*observed-path target-first rate* `TF / (TF + SF)` with n and a 95 % Wilson interval, a Long/Short and
FRESH/EXTENDED/MATURE breakdown, the separate ineligible cohort, and a table with
entry, stop (1R), target (2R), status, hit time, MFE/MAE and checkpoints. It is
labelled research, gross (no fees/slippage/funding) and not an execution signal.
Ambiguous, open, neither and unavailable are never folded into the rate.

## Assumptions and limitations (do not paper over)

1. **1 ATR = 1R is an experimental proxy.** It is *not* the live CPC structural
   stop or its sizing. A result here says nothing about the CPC stop/target.
2. All results are **gross**: no fees, slippage, funding, partial fills or queue
   position. Levels are assumed filled at the level price; real stops gap.
3. Bars are last-trade prices; entry is a BBO snapshot and exits would cross the
   other side of the book. Spread cost is not deducted (recorded per hypothesis).
4. The entry BBO is a REST snapshot; `requested_at_ms..received_at_ms` bounds it.
   Exchange update time is `time` of bookTicker (age is recorded; a non-updating
   book is a *standing* quote, so age above `max_bbo_age_ms` is treated as
   unproven, not as proof of a bad price).
5. Up to 60 s of the path after entry (`blind_prefix_ms`) and the final partial
   horizon minute (`blind_suffix_ms`) are unobserved by design. A level touched
   there is not seen. Every rate is explicitly conditional on observed full 1m
   bars; it is not an absolute first-hit or strategy-win estimate.
6. A 1m gap is treated as unknown, not as "no trade", so illiquid symbols can end as
   `EXPIRED_INCOMPLETE`. That is a deliberate, visible loss of samples.
7. Only symbols that triggered are observed (selection): this is a conditional
   statistic, not a strategy expectancy. Overlapping episodes across symbols are
   correlated (BTC-led moves); the Wilson interval treats them as independent and
   is therefore optimistic.
8. The cap/late-cycle deferral can delay the first trigger of an episode.
9. Thresholds and geometry are hypotheses. Changing config changes `config_sha256`;
   do not tune on the observed sample.

No claim of profitability is made or implied.

## Promotion criteria

Unchanged from ADR-005 plus: a costed replay of the same frozen hypotheses
(measured spread, slippage, fees, funding) with net expectancy whose confidence
interval excludes zero, stratified by cohort, direction and `late_entry_risk`; a
comparison against the structural CPC stop; at least 30 independent forward days
under a frozen `config_sha256`; independent review; and a separate operator
decision and ADR. This lane never becomes an execution input by itself.

## Rollback

* Soft: set `"enabled": false` in `research_lab/config/cpc_explosion_target_path_v1.json`
  (next cycle writes only a `DISABLED` marker; the observation lane is unaffected).
* Hard: remove the config file (phase becomes a no-op) or restore the previous
  `cpc_explosion_telemetry_service.py` / `cpc_explosion_telemetry_input.py` /
  UI files from the pre-deploy backup and delete the two new modules.
* Data: `data_lake/research/cpc_explosion_target_path_v1/` and
  `research_lab/runtime/cpc_explosion_target_path_latest.json` may be kept or
  deleted; nothing consumes them. `/api/cpc/explosion/targets` returns
  `available=false` without the file.

## Proposed deployment and verification (for Codex; not performed here)

1. Read live evidence first: cron id 5 command, `research_lab/runtime/cpc_explosion_telemetry_status.json`
   (HEALTHY, duration ~110-160 s), disk headroom of `data_lake/research/`.
2. Timestamped backup of the live files to be replaced (service, input, UI app.py,
   telemetry.js/html) and record the path in the changelog.
3. `scp` to `/tmp`, move into place; add the target config **with `"enabled": false`
   first**; `python -m py_compile`; run the focused suites; restart only the V4 UI
   container (static/template/app changes). The cron container picks up Python on
   the next run. Do not restart Collector, CPC or V4 execution.
4. Enable (`enabled=true`) at a 5-minute boundary; watch two consecutive cycles:
   main status `evaluation_complete`, `duration_ms` (< ~200 s), target `job.state`,
   `job.tracking.requests <= 120`, no `phase_deferred_cycle_late`.
5. Verify a real hypothesis end-to-end: `entry.bbo.requested_at_ms >= trigger_known_at_ms`,
   `first_bar_open_ms > entry.time_ms`, long entry == ask / short == bid, levels
   == entry -/+ 1R / 2R of `atr_prior`, one hypothesis per episode across at least
   two attaches, authority fields NONE, `/api/cpc/explosion/targets` and the
   `/telemetry` panel. Confirm raw observation ledger rows are unchanged in shape.
6. Confirm the first terminal outcomes only after a hypothesis' bars have closed;
   until then `OPEN` is correct. First
   `OBSERVED_NEITHER_THROUGH_LAST_FULL_BAR` needs the 4 h horizon plus the
   required full-bar close/publication evidence.
7. Rollback drill: flip `enabled=false` and confirm the marker and unchanged
   observation lane.

## 2026-09-27 deployed cadence and ownership

The target-path ledger now lives on `192.168.8.61` with the main EXPLOSION
ledger. A tracking-only runner retries open frozen hypotheses every minute. It
passes no observations into the episode builder, so it cannot create episodes,
hypotheses, candidates, plans or orders. The 5-minute scan remains the sole
observation/episode creation boundary. A shared host lock makes minute ticks
that overlap the complete main host cycle successful no-ops. TrueNAS remains
the UI and trading authority host and receives only the bounded latest file.
