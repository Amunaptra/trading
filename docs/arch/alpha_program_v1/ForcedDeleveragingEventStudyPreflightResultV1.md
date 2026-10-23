# Forced-Deleveraging Event Study Preflight Result V1

Date: 2026-08-30  
Status: `BLOCKED_PRE_OUTCOME_DATA_READINESS`  
Authority: `RESEARCH_ONLY_PREFLIGHT`  
Runtime authority: `NONE`

## Outcome

The event-study definition is frozen and price outcomes remain unopened. The
row-level batch source-partition audit removed the fill-coverage blocker. One
independent blocker remains:

1. `MISSING_HYPERLIQUID_POINT_IN_TIME_OI`

This is a data-readiness result, not a strategy or expectancy result.

## Frozen design

- Venue/assets: Hyperliquid BTC and ETH perpetuals.
- Raw event: unique liquidated-user long-liquidation notional in 15-minute UTC
  bins, prior-only rolling 30-day 99th-percentile trigger.
- Merge: trigger gaps at most 120 minutes.
- OI conditioning: Hyperliquid OI baseline at `t-1h`, trough through `t+2h`;
  deleverage uses prior-only 30-day q10, churn is above `-0.5%`.
- Outcomes: peak dislocation through 2h, 6h/24h displacement and recovery
  censored at 24h.
- Trading/PnL claim: none.

The known raw gap still expands to candidate times
`[2025-07-26T11:00Z, 2025-08-26T12:00Z)`. Independently, the batch source-hour
manifest proves a 1,146-hour eligible run from `2025-08-23T09:00Z` through
`2025-10-10T03:00Z`. After the frozen warmup and outcome reservation, the
usable event-candidate interval is `2025-09-22T09:00Z` through
`2025-10-09T03:00Z`.

## Why existing alternatives were rejected

- Binance OI is not Hyperliquid OI and would mix venue ownership.
- The free `Chainticks/perp-data` Hyperliquid OI tree was inspected through the
  Hub API. It contains daily partitions from 2023-05-20 through 2024-04-28 and
  a few isolated 2026 dates, but no July-October 2025 partitions.
- Dwellir documents live market context but explicitly does not reproduce
  historical standalone OI.
- CryptoHFTData reports Hyperliquid OI beginning 2025-09-29, too late for the
  30-day causal lookback within the currently imported fill window.

The official matching source remains Hyperliquid requester-pays
`asset_ctxs/YYYYMMDD.csv.lz4`, which contains per-minute OI and venue price
context. It must be acquired and audited or replaced by an independently
parity-proven source.

After the batch fill proof, the exact OI acquisition window is 48 daily objects
from `20250823` through `20251009` inclusive. No AWS-free mirror with matching
venue ownership, date range and cadence was found. This is recorded in
`docs/arch/alpha_program_v1/HyperliquidPointInTimeOIAccessDecisionV1.md`.

## Batch fill proof

The earlier metadata min/max greedy proposal was rejected because individual
batch files concatenate non-adjacent `_src` hours. The full 681-file content
audit instead used the row-level official source-hour key. It found 1,783
eligible logical hours and quarantined only `2025-08-23T08:00Z`, where block
`706113001` occurs twice with conflicting raw identities. The fill prerequisite
now passes without rewriting or silently repairing the corpus.

## Evidence and next ordered work

- Contract:
  `docs/arch/alpha_program_v1/ForcedDeleveragingEventStudyContractV1.md`
- Machine preflight:
  `research_lab/reports/forced_deleveraging_event_study_preflight_v1_20260830.json`
- Preflight payload SHA-256:
  `07902af77851845fbeb00b428694d542aec07ad0ed596e30f900589aeffe1ed4`
- Preflight file SHA-256:
  `39e549a45f6fb3d5b991361a8bbe09ee61a51dd2366c20d49b3c671612c41f61`

Next order:

1. acquire and audit Hyperliquid point-in-time `asset_ctxs` OI;
2. prove unique-`tid` Hyperliquid price continuity;
3. construct prior-only liquidation events before any outcome read;
4. rerun preflight; only a PASS may authorize Development outcome construction.

Collector, V4, exchange state and capital were not changed. Rollback removes
the contract, preflight implementation/tests/report and this result document.

Signature: FORCED_DELEVERAGING_PREFLIGHT_FILL_PASS_OI_BLOCKED
