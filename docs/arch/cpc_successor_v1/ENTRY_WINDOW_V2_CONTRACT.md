# CPC Successor — Entry Window V2 measurement contract

Date: 2026-10-01. Status: AUTHORIZED PREPARATION AND TEST ONLY.

Operator instruction, in response to the stated regime-context/closed-5m proposal:
`Yeni giriş sözleşmesini hazırlayıp test et`.
This is not a V4 promotion seal, parameter-validation claim or order authority.
Original V1 policy, decision evaluator and its seal remain untouched.

## Exact map and ownership

Closed 1h/complete 4h context -> frozen 5m base -> closed 5m breakout OR current
closed retest/reclaim -> explicit structural stop, target and room -> later
contemporaneous BBO/depth/fees join -> causal decision/outcome validation ->
separately approved V4 Demo adapter. Last three steps are NOT wired by V2.

Current implementation detail: a manual current-book/fee join and a no-IO
admission core have since been tested (addenda below). The end-to-end continuous
path, outcome/economic validation and V4 adapter remain unwired/unapproved.

The model owns setup observation, not order submission. Collector owns neither
the new calculation nor a new requested feed. No new all-universe feed or
background V2 service is introduced in this prototype.

## Initial, explicit, unvalidated measurements

- The last 12 closed 5m bars before the closed 1h context form one frozen base.
  This is a one-hour base, not a window selected after seeing an outcome.
- Long crosses the frozen base high on a closed 5m close; Short is symmetric
  below the frozen base low. A wick or unfinished candle cannot confirm it.
- A current same-bar breakout is distinct from an earlier breakout. An old
  signal is never emitted as a fresh current entry. A later route needs a
  current wick retest of the frozen level and a closed directional reclaim.
- A closed failure back inside the base invalidates the setup; restart requires
  a new frozen context identity, not repeated chasing under the old identity.
- The adverse extreme of the current confirmation bar and its two predecessors
  supplies an inspectable 3-bar structural stop. Risk is entry-to-stop distance,
  NOT the V1 impulse's already-realized 1h price change.
- Entry extension is entry-to-breakout-level / structural risk. Maximum 1R,
  quote-volume 10m, room 2.25R, target 2R, cost 0.25R and net target 1.5R retain
  the V1 stated bounds. No threshold optimization has been performed.
- All causally confirmed 1h pivot prices are retained; choose the nearest one
  beyond the NEW 5m reference, not a stale barrier selected at the old 1h price.
  No barrier means room is unknown, not infinite; insufficient room still waits.
- 1h/4h ADX/DMI direction/confidence remain in context. They cannot erase an
  observed 5m transition pattern; they are still unvalidated, not omitted.

The 12/3-bar choices are explicit structural hypotheses, not empirically derived
winning parameters. Their economic quality must be challenged, not assumed.

## Data and authority contract

Complete contiguous base and latest closed 5m evidence are mandatory. Future
bars are invisible to each replay step, duplicate/gapped/malformed bars fail
closed, and a pivot is eligible only after its two right-hand bars are closed
before the frozen 1h context. Bound: max 100 input bars, max 12 post-context bars.

Prototype status is WAIT_BREAKOUT, WAIT_RETEST, INVALIDATED, WAIT_GEOMETRY,
ENTRY_WINDOW_OBSERVED or UNAVAILABLE. ENTRY_WINDOW_OBSERVED is NOT READY_TO_TRADE.
No contemporaneous book, executable depth, observed Demo fees or receipt clock
may be synthesized from historical OHLC. Missing cost evidence prevents economic
validation and V4 publication. No direct order API, reservation or adapter exists.

## Falsifiability and next decision

Functional tests must prove Long/Short symmetry, early closed-bar visibility,
no stale-signal relabeling, real retest/reclaim, explicit geometry, no future
barrier/bar leakage, invalidation and fail-closed chronology/authority.

Real OHLC replay may prove earlier PATTERN observation, not a historical fill,
net expectancy or profitable entry. V2 is falsified economically if separate
chronological validation after actual executable costs fails expectancy,
drawdown, regime/side stability or stop/target ordering requirements of ADR-001.
Do not select winning parameters from the displayed USUSDT result.

Live early detection still needs timely 5m evidence BEFORE the 1h move matures.
The new hourly rejected-control measurement lane does NOT establish that feed
coverage. Promote a five-minute admission path only after its source, resource
budget and contemporaneous cost contract are proven and explicitly authorized.

## Rollback and isolation

### Bounded admission preparation (2026-10-02 local)

Inert no-IO core accepts caller-supplied Public universe independently of V1
hourly gates, retains 24 bars/symbol and coalesces newest closed work with repeated
freshness checks. Max-12 batch is not a position/candidate limit. Both-side pure
evaluation uses exact matching closed context; no transport or market-read worker
is installed. 154 local/live tests, saved actual STX receipt replay reproduces
WAIT_BREAKOUT for both sides with zero requests/writes. Synthetic 600-symbol
scheduling is NOT live coverage or capacity proof. Full map and unapproved next
activation proposal: `ENTRY_ADMISSION_V2_IMPLEMENTATION.md`.

### Public source/current-market implementation (2026-10-02 local)

Manual one-symbol/one-close Public transport and pure current-book/fee join are
implemented. Real STXUSDT closed candle received +702ms; source/book/Demo fee
capture completed +7588ms. Both sides WAIT_BREAKOUT, not an accepted entry.
135 local/live functional tests verify fixed stop/target under price chase,
cost-in-R, source freshness and no-order boundary. This does not install an
automatic admission worker or authorize V4 publication. Public book plus Demo
fees remain a Public estimate, not Demo executable depth or a fill.
Details and failed/successful artifacts: `ENTRY_MARKET_JOIN_V2_IMPLEMENTATION.md`.
The 12th closed post-context bar allows receipt delay; the 13th remains rejected.

### V2.1 preparation addendum (2026-10-01)

Barrier evidence now retains stable identity, age, confirmation and closed-breach
lifecycle. The ALL_CONFIRMED_LEGACY nearest-price rule and all bounds remain
unchanged. A separate unbroken-only comparison is a hypothesis, NOT promoted.
USUSDT room stays insufficient in both variants (0.398910R / 0.547684R).

The no-IO Public closed-5m receipt validator is implemented, not feed-wired.
Source/environment, first-known receipt, latest-close and caller-declared
close-delay budget are required; refreshing stale data cannot refresh an entry.
Collector Demo 5m rows are not substituted as Public. Actual executable costs
and V4 publication remain absent. 115 local/live successor tests passed.
See `BARRIER_AND_5M_SOURCE_REVIEW_V2_1.md` for evidence and remaining map.

These new files are inert and imported only by their manual probe and tests.
Removing the V2 prototype/config/test/probe leaves V1 and live workers intact.
Preserve all generated evidence. No Collector, V4, main app, execution policy,
historic ledger, original falsifiability card or service schedule was modified
for V2 preparation.
