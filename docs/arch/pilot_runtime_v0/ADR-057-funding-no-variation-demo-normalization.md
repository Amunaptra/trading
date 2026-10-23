# ADR-057 — Funding NO_VARIATION Demo normalization

Date: 2026-09-24  
Scope: CPC Demo decision path only  
Collector: unchanged

## Decision

The raw `funding_z30` remains `null` when its prior settlement window has zero
variance. The derivative producer now publishes an explicit
`CPCFundingQualityV1` state and the Demo decision normalizes only a proven
`NO_VARIATION` state to the neutral decision signal `0.0`.

This is not a generic null-to-zero conversion:

- `DEFINED`: consume the finite raw z-score.
- `NO_VARIATION`: raw z-score stays null; decision-only normalized signal is
  zero.
- `INSUFFICIENT_HISTORY`, `MISSING`, `LATEST_REJECTED`, `INVALID_MATH` and
  `ZERO_VARIANCE_BREAK`: remain fail-closed.
- A flat prior window whose current settlement changed is
  `ZERO_VARIANCE_BREAK`, not `NO_VARIATION`.
- Existing receipt, provenance and maximum 9-hour age checks remain binding.

An independent directional absolute-funding guard remains active. Longs are
rejected at current funding `>= 0.001`; shorts are rejected at current funding
`<= -0.001`. This prevents the statistical neutralization from hiding an
economically crowded absolute funding level.

## Evidence and boundary

The earlier paired retrospective did not prove economic promotion. The forward
telemetry nevertheless established the operational defect: 161 of 515 current
symbols were unavailable because constant valid funding windows produced an
undefined z-score. Live raw-store inspection found 159 genuinely unchanged
windows and two flat-baseline/current-change cases; the latter now stay closed.

Observed absolute funding in the 161 telemetry symbols was 0.00004299 to
0.0001. Across the current funding store, absolute p99 was approximately
0.00093111, while the selected 0.001 guard isolates only the extreme tail.
This change is authorized for Binance Futures Demo observation only and is not
mainnet promotion evidence.

## Verification and rollback

Required before accepting the deployment:

1. derivative, snapshot, decision, portfolio and telemetry contract tests;
2. full Alpha Program regression;
3. V4/CPC regression;
4. timestamped backup of every replaced source file;
5. snapshot service HEALTHY and fresh candidate-pool publication;
6. unavailable count must fall only for explicit `NO_VARIATION` rows;
7. Collector container identity and uptime must remain unchanged.

Rollback restores the timestamped source backup and restarts only the CPC
snapshot and V4 manager containers. No Collector restart is permitted.
