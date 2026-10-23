# Basis Forward Capture Contract V1

Date: 2026-08-17  
Owner: Alpha Program research data sidecar  
Runtime authority: `NONE`

## Purpose

Collect the point-in-time execution evidence missing from the frozen
`HYP-PERP-BASIS-CONVERGENCE-0005-V0` candidate without changing the production
collector, Feature Engine, MarketContext, allocator or Execution Layer V4.

## Sources and Scope

- Binance live public Spot WebSocket streams.
- Binance live public USD-M Futures WebSocket streams.
- Frozen core-10 universe: `ADAUSDT`, `AVAXUSDT`, `BNBUSDT`, `BTCUSDT`,
  `DOGEUSDT`, `ETHUSDT`, `LINKUSDT`, `SOLUSDT`, `SUIUSDT`, `XRPUSDT`.
- Per venue and symbol: `bookTicker` and partial `depth20@100ms`.
- The process keeps the latest state in memory. It does not persist the raw
  100ms stream.

## Observation Rule

- Bucket: UTC-aligned closed 5 minutes.
- Capture: one second after the bucket boundary.
- One parent record contains all ten symbol observations.
- Every observation preserves source update identifiers, exchange event times
  when Binance supplies them, local monotonic receipt timestamps, BBO, and the
  first twenty bid and ask levels for both venues.
- Spot streams that do not publish exchange event time retain `null` for that
  field; receipt time is never relabelled as exchange time.

## Fail-Closed Quality Contract

An observation is eligible only when all four required components exist and:

- both venue connections have received a message within 3 seconds;
- each depth snapshot is at most 3 seconds old;
- each BBO snapshot is at most 30 seconds old;
- spot/perpetual depth receipt-time skew is at most 3 seconds;
- BBO-to-depth top-of-book divergence is at most 2 bps per venue;
- bids and asks are positive, ordered, non-crossed and non-empty.

Ineligible observations are still written with deterministic reason codes.
They are evidence of capture quality, not trading observations.

## Storage and Integrity

- Durable path:
  `data_lake/research/alpha_program_v1/perp_spot_basis_forward/date=YYYY-MM-DD/basis_5m.jsonl`.
- Health snapshot:
  `research_lab/runtime/basis_forward_capture_status.json`.
- Daily partitions are append-only.
- Each record contains the previous record SHA-256 and its own canonical
  payload SHA-256, forming one chain across file and day boundaries.
- The health snapshot is atomic and is not a research outcome source.

## Ownership and Prohibitions

- The sidecar has no API key, exchange account, order, position, TradeIntent,
  ExecutionPlan, leverage, margin or capital path.
- It does not read or write V4 runtime state.
- It does not modify or import the production collector.
- It cannot make the frozen candidate Development-ready until enough eligible
  forward history exists and the operator separately approves a sealed window.
- No signal, strategy decision or outcome calculation occurs in this service.

## Rollback

Stop and disable `alpha-basis-forward-capture.service`, remove its unit and
research-only code, and retain or archive the append-only evidence partitions.
No production runtime rollback is required.
