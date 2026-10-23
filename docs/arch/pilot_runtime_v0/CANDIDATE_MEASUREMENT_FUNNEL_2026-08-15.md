# Candidate measurement-only funnel — 2026-08-15

Status: **COMPLETE / RESEARCH-ONLY / NO EXECUTION AUTHORITY**

## Scope and evidence

- Source: Binance USD-M public daily archives, not Demo runtime data.
- Common closed-bar window: 2026-02-12 through 2026-05-18.
- Universe: the ten frozen Demo symbols.
- Inputs: 2,880 ZIP archives and 391,680 closed OHLCV bars.
- Replay order: event time, then `1h -> 15m -> 5m`, symbol and event identity.
- Stream digest: `9eb214eddd69fbbdfd2dabd39f1f436934ffe23b153ac89fe2d80a0640dd77ae`.
- Report digest: `5ffe6fb1790f20a86dc4d8c7399af663957c5b226e59c02d32ae03abbf6a503d`.
- Artifact SHA-256: `4f899dd7480373eaae6d539e44eebb37e4230966537a93d8334fc35bc48b4cd5`.
- Live artifact: `data_lake/research/candidate_measurement_replay/measurement_funnel_20260212_20260518_v1.json`.

## Raw funnel observations

| Measurement | Count |
|---|---:|
| 1h context windows | 91,680 |
| 15m LONG impulse windows | 4,351,040 |
| 15m SHORT impulse windows | 4,350,682 |
| Causal 15m pivot highs | 13,347 |
| Causal 15m pivot lows | 13,777 |
| Closed 15m upward structure breaks | 13,014 |
| Closed 15m downward structure breaks | 13,229 |
| LONG retest-distance windows measured | 52,056 |
| SHORT retest-distance windows measured | 52,912 |
| LONG post-break 5m trigger windows measured | 52,042 |
| SHORT post-break 5m trigger windows measured | 52,912 |

The report contains 316 bounded distribution summaries. Quantiles use a
deterministic hash sample capped at 4,096 values per distribution; count, min,
max and mean cover every observation.

## What this proves

The archive, causal ordering and measurement plumbing are capable of finding
market structure in both directions. Therefore a zero-signal runtime cannot be
explained by an absence of raw 15m structure alone. The next diagnosis must
measure attrition at the exact candidate rules: 1h context/failure latch,
qualifying normalized impulse, pullback/retest, room-R and closed 5m reclaim.

## ADR-053 impulse discovery feasibility

The operator-approved offline discovery rule was implemented and tested. The
first run exposed rolling-window phase explosion: 305,058 anchor identities
from 92,160 closed 15m bars because origin moved while an old endpoint remained
inside the window. ADR-053 was corrected so discovery emits only when the
current closed bar is the new directional endpoint.

Corrected 96-day result across four lookbacks and both directions:

- unique causal anchors: 91,357;
- UP: lb4 13,423; lb8 13,497; lb12 10,979; lb16 9,152;
- DOWN: lb4 12,513; lb8 12,836; lb12 10,245; lb16 8,712;
- v3 report digest:
  `3f6afd07dbf91583606e49b293da7d5b9dfb7412b3bcf9fb8812f5ee04825566`;
- v3 artifact SHA-256:
  `e0c13583635323aa17403b383073abd7a30c92e2e37972c7fb24f1f31e958616`.

ATR14 anchor distributions show that lookback is structurally material rather
than a harmless implementation detail. Median impulse ATR ranges from about
1.07 at lb4 to 2.80 at UP lb16. Exact latch attrition therefore requires an
explicit impulse-ATR research domain and cannot silently select one lookback or
threshold from these in-sample results.

## Operator-approved impulse ATR attrition

The approved offline domain is frozen in
`candidate_attrition_domain_v1.json`: lookbacks 4/8/12/16, ATR14 and minimum
impulse ATR 1.0/1.5/2.0/2.5/3.0, with side-separated cohorts and no automatic
best selection or execution authority.

Aggregated across lookbacks:

| Min impulse ATR | UP pass | DOWN pass | UP 1h evidence | DOWN 1h evidence |
|---:|---:|---:|---:|---:|
| 1.0 | 37,051 | 35,200 | 37,045 | 35,186 |
| 1.5 | 27,801 | 26,189 | 27,797 | 26,187 |
| 2.0 | 20,183 | 18,591 | 20,179 | 18,590 |
| 2.5 | 14,374 | 12,757 | 14,370 | 12,757 |
| 3.0 | 10,000 | 8,507 | 9,997 | 8,507 |

The two required closed 1h bars are available for virtually every qualifying
anchor. Therefore the historical data join is not the attrition bottleneck.
The next material decision is the explicit latch policy domain over retained
impulse ratio or adverse close return, including latch TTL.

- domain digest:
  `4b5bffd63c8e560adcdadf18fa7512cfc769a997a30b0bf9f6a176423062590d`;
- v4 report digest:
  `4024149eab1fd91512751cf43bb1a33f34ee2a230a3796d7680ef7583958c98d`;
- v4 artifact SHA-256:
  `5777fae1e09ecc47a6826291142331b3ef913e892ea3bba116025a91be9a3887`.

## Operator-approved latch to structure-break attrition

The latch domain was frozen as two independent policy families; rules are not
combined or scored:

- retained impulse ratio `LTE 0.25 / 0.50 / 0.75`;
- adverse closed-1h return `GTE 10 / 25 / 50 bps`;
- latch TTL `1h / 2h / 4h`.

At minimum impulse ATR 2.0, aggregated across lookbacks and directions:

| Latch policy | Latches | Break 1h | Break 2h | Break 4h |
|---|---:|---:|---:|---:|
| retained ≤ 0.25 | 6,158 | 3,438 | 4,070 | 4,593 |
| retained ≤ 0.50 | 11,150 | 4,013 | 5,226 | 6,384 |
| retained ≤ 0.75 | 18,695 | 4,315 | 5,975 | 7,865 |
| adverse close ≥ 10 bps | 15,990 | 3,652 | 4,963 | 6,486 |
| adverse close ≥ 25 bps | 10,893 | 3,080 | 3,984 | 4,992 |
| adverse close ≥ 50 bps | 5,595 | 2,067 | 2,501 | 3,007 |

The latch and structure-break gates retain thousands of observations even in
the stricter cohorts. They do not explain a zero-signal system by themselves.
The next exact attrition boundary is ATR-normalized broken-level retest.

- latch-domain digest:
  `af86732ec0d1d671b9050fbe68839c77044904396d068f41b9bc8095efbae604`;
- v5 report digest:
  `744cf319abf3e4e9caeaf6dca052bda9dd14ba66166de6ab19702a0c2a751049`;
- v5 artifact SHA-256:
  `3f571dbdb52de85729b3aa2b5a2ee71e396452ce137b055ff923a78f1d633038`.

## Exact-break retest measurement

For every exact structure break, the closest nonnegative broken-side close was
measured over 2/4/8/16 later closed-15m bars using ATR14 frozen at the break.
No retest tolerance was applied.

At minimum impulse ATR 2.0 and latch TTL 2h:

| Latch cohort | Horizon | Retest measurement available | No broken-side close | Endpoint wick breach |
|---|---:|---:|---:|---:|
| retained ≤ 0.25 | 2 bars | 3,452 | 618 | 36 |
| retained ≤ 0.25 | 8 bars | 3,758 | 312 | 451 |
| retained ≤ 0.25 | 16 bars | 3,827 | 225 | 759 |
| adverse ≥ 50 bps | 2 bars | 2,147 | 354 | 15 |
| adverse ≥ 50 bps | 8 bars | 2,329 | 172 | 220 |
| adverse ≥ 50 bps | 16 bars | 2,364 | 123 | 350 |

Across lookback/side subcohorts, median closest retest distance generally falls
from roughly 0.57-0.82 ATR at two bars to 0.17-0.33 ATR at sixteen bars. Retest
availability is not zero. Exact qualification is blocked by the unresolved
Failure invalidation owner documented in proposed ADR-054.

- v6 domain digest:
  `663ec47c976eb62249dc19f93923161c342d27c956837219db8dc01bbdeb56a2`;
- v6 report digest:
  `c6eca3ab2dd2557a0b640b9c719d23aceac32b870d9fc7b373743a71a66870e6`;
- v6 artifact SHA-256:
  `8d369cf698d0b2ce737e756dcf56e3e9a621b2c2b729292e72683e7b98ea5254`.

## ADR-054 exact invalidation and retest qualification

ADR-054 was operator-approved and implemented offline. Failure invalidation is
the exact impulse endpoint after it matures into the causal opposing 15m pivot;
a later extreme supersedes the old phase and a closed-15m endpoint breach
invalidates retest qualification.

The retest domain is explicit: max distance 0.25/0.50/0.75/1.00 ATR15 and TTL
1h/2h/4h. At minimum impulse ATR 2.0:

- causal endpoint invalidation confirmed: UP 6,052; DOWN 5,902;
- endpoint unconfirmed: UP 9,211; DOWN 7,806;
- phase superseded before latch: UP 4,916; DOWN 4,882.

Representative exact cohorts with latch TTL 2h:

| Latch cohort | Breaks | Retest tolerance/TTL | Qualified | Invalidation breach | TTL expired |
|---|---:|---|---:|---:|---:|
| retained ≤ 0.25 | 2,682 | 0.25 ATR / 2h | 1,064 | 150 | 1,468 |
| retained ≤ 0.25 | 2,682 | 0.50 ATR / 2h | 1,492 | 127 | 1,063 |
| retained ≤ 0.25 | 2,682 | 1.00 ATR / 2h | 1,944 | 106 | 632 |
| adverse ≥ 50 bps | 1,308 | 0.25 ATR / 2h | 498 | 56 | 754 |
| adverse ≥ 50 bps | 1,308 | 0.50 ATR / 2h | 710 | 47 | 551 |
| adverse ≥ 50 bps | 1,308 | 1.00 ATR / 2h | 909 | 37 | 362 |

Exact retest qualification still produces hundreds to thousands of events, so
it does not explain a zero-signal runtime. The next boundary is causal 5m pivot
availability and later failed-reclaim trigger.

- v7 domain digest:
  `f38fc3b65ff7d02d5f6cef711f38fddbf43d551a7ec159f8495d45ee6e9200e7`;
- v7 report digest:
  `989b2d631a3c6c2a4411855015a1bd9c245bca8262fd7eb5a5c21087d1d522be`;
- v7 artifact SHA-256:
  `c24ea09e4b47f6d6ff16f2694b38af09aee833393f952240e5503098f525deb0`.

## Exact 5m pivot and failed-reclaim trigger

The continuous closed-bar runtime semantic was frozen as the first causally
confirmed 5m pivot after retest. Selecting the latest pivot at the end of a
research horizon is forbidden hindsight. Trigger measurement horizons are
3/6/12/24 later closed-5m bars; the pivot confirmation bar cannot trigger.

At minimum impulse ATR 2.0, latch TTL 2h and retest 0.50 ATR / 2h:

| Latch cohort | Exact retests | Causal 5m pivots | Trigger 3 bars | 6 bars | 12 bars | 24 bars |
|---|---:|---:|---:|---:|---:|---:|
| retained ≤ 0.25 | 1,492 | 1,492 | 422 | 624 | 808 | 1,007 |
| adverse ≥ 50 bps | 710 | 710 | 221 | 318 | 392 | 478 |

The 5m pivot/trigger chain also retains hundreds to thousands of events. The
remaining mandatory candidate boundary is exact structural room-R followed by
cost/liquidity and PIT/OOS economic evaluation.

- v8 domain digest:
  `d29ef37a078832e62807736a0514dc1edf22a71a71b812aa28e3477cc51ec043`;
- v8 report digest:
  `84239ed24b3639229773da4c5cb8cbf0a877c316b87637a948a0b900ec3c68b6`;
- v8 artifact SHA-256:
  `06e80597427cf4bdf67e0ad23f171de50f36948d230d56971c2f87a2be6addcf`.

## Exact structural room-R bottleneck

Structural room was bound to the exact retest close. Risk uses the ADR-054
impulse-endpoint invalidation; reward room ends at the nearest causal closed-15m
blocking pivot confirmed by retest time. No future pivot is used.

At minimum impulse ATR 2.0, latch TTL 2h and retest 0.50 ATR / 2h, a room
primitive existed for every representative retest. The failure is therefore
not missing data or missing pivots: the resulting reward-to-risk geometry is
almost always too small.

| Latch cohort | Room measurements | Pass >=0.25R | Pass >=0.50R | Pass >=0.75R | Pass >=1.00R |
|---|---:|---:|---:|---:|---:|
| retained <= 0.25 | 1,492 | 6 | 0 | 0 | 0 |
| adverse >= 50 bps | 710 | 3 | 1 | 1 | 1 |

Across retained lookback/side subcohorts, median room was approximately
0.0143-0.0172R, p75 0.0284-0.0357R and p95 0.0711-0.0911R. The previously used
0.75R guardrail was a conservative heuristic, not an OOS-derived value; under
the current canonical geometry it would reject every retained observation and
all but one adverse-cohort observation.

This identifies the first measured zero-signal bottleneck. The threshold must
not be lowered merely to manufacture trades. A separate architecture decision
is required to determine whether Failure is economically infeasible as defined,
or whether invalidation/blocking-structure ownership was specified incorrectly.

- v10 domain digest:
  `1e3f8d9b323c93b899071508b8907726fbeb92908cb90a225eec692bc7d48160`;
- v10 report digest:
  `2a43d14718d2452d22dcaf30c48ed594e7745807020ceb1cdb9748aa0a65cce4`;
- v10 artifact SHA-256:
  `374d38fa5a1c43674422d0535b429267a3f697b39b8cea132c0315d872580d0d`.

## ADR-055 room-geometry feasibility comparison

Operator-approved offline comparison preserved ADR-054 and measured two
noncanonical alternatives on the identical retest cohort. External pre-impulse
blocking structure (B) barely improved survival: retained pass counts were
29/10/2/2 at 0.25/0.50/0.75/1.00R. Retest-local risk (C) produced
1,297/1,107/944/778 passes, but through microscopic geometry rather than
credible gross room.

For C, retained subcohort median initial risk was 1.49-2.24 bps and median gross
room 1.45-2.15 bps. The adverse mirror was similarly small at 2.21-3.34 bps
risk and 1.72-3.62 bps room. Because historical fees, spread and slippage are
not yet applied, this is not economic eligibility. ADR-054 remains canonical;
B is rejected as a remedy and C is not promoted.

- v12 report digest:
  `f041e8b5f0e7499c55829283f24f2588334c9feab4723c073320e4173d012ebf`;
- v12 artifact SHA-256:
  `9bb4f86e75bce4858707acbac9abac6d6e049c2841b1a23302f8c0c98ef64e5a`.

## Joint structural-room and cost sensitivity

The approved measurement domain now includes explicit, non-PIT round-trip cost
sensitivities 2/4/6/8/10 bps. Counts require the same event to pass both room-R
and gross-room-above-cost; separate marginal counts are not treated as joint
evidence.

For local-risk C in the retained cohort, minimum 0.50R jointly retained
630/326/210/135/104 events across 2/4/6/8/10 bps. Minimum 1.00R retained
480/253/166/100/74. These observations keep C eligible for outcome measurement
only; they do not reverse its noncanonical status and do not establish net
expectancy. Realized causal TP/SL path and effective-dated costs remain absent.

- v14 domain digest:
  `3abcd9380e4934ecb814a2ff8420aba73be8eaee2941d8a32b099f7df672c2df`;
- v14 report digest:
  `df15d93ca76094807da98ace9c1f716a654338bb0c02311828cd222a43738374`;
- v14 artifact SHA-256:
  `e7b5585ae872f262defa5e70171be9db27951e98ffc1f45aab4f77d8dd0fba89`.

## Causal post-trigger outcome measurement

ADR-056 separates retest-time room eligibility from executable outcome entry.
Outcome entry is the later closed-5m trigger close; bars are scanned strictly
after it. Target/stop same-bar touches remain ambiguous and are never wins.

At the joint local-risk C filter minimum 1.00R plus gross room above 8 bps, the
8-hour retained cohort recorded 38 target-first, 29 stop-first and 3 ambiguous
events. The adverse cohort recorded 23/12/1. Cohorts may overlap and cannot be
summed. This is the first nonzero gross outcome evidence, but it is still one
in-sample reference grid without effective-dated costs or untouched OOS.

- v15 domain digest:
  `bf728b3d6c02d8747f71c85330b3bff1f84b0f65fd8b42975a76d20e3cf55416`;
- v15 report digest:
  `d48fb3f32a27abf08f481a2aaed99fc0cf660ca5e74f15d3dc1851c91a394f03`;
- v15 artifact SHA-256:
  `3257dd179ef30cea4cea4dedd8d3b6946acbdb0d84cd8a29e2167cad09b93df5`.

## What this does not prove

- No alpha threshold was applied and no strategy eligibility was evaluated.
- A measured post-break window is not a valid retest or trigger.
- No setup, intent, order, fill or execution authority exists in this artifact.
- Current tick/lot/min-notional and fees were not backdated.
- Promotion remains blocked pending effective-dated metadata and longer
  historical coverage.

## Architecture conformance

- Collector: unchanged.
- live V0: unchanged.
- V4 and Demo execution: unchanged.
- Candidate execution permission: remains false.
- Output is a bounded cold-path research artifact, not a hot-path input.

Rollback: remove the two measurement modules, the explicit domain file, its
tests, this report and the isolated research JSON artifact. No runtime state
rollback is required.
