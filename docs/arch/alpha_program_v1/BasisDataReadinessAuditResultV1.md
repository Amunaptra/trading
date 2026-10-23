# Perpetual–Spot Basis Data Readiness Audit V1

Date: 2026-08-17  
Candidate: `HYP-PERP-BASIS-CONVERGENCE-0005-V0`  
Frozen specification SHA-256: `b53c4be25e5593408391c2692406209d9e01f0e98fa95417b5dab00c360bbe48`

## Decision

`BLOCKED_DATA_NOT_READY`

No Development outcome run was performed. Validation and Holdout were not read.
This is a data-readiness decision, not a falsification of perpetual–spot basis
convergence.

## Audited Scope

- Universe: frozen core-10 (`ADAUSDT`, `AVAXUSDT`, `BNBUSDT`, `BTCUSDT`,
  `DOGEUSDT`, `ETHUSDT`, `LINKUSDT`, `SOLUSDT`, `SUIUSDT`, `XRPUSDT`).
- Development months: 2025-02 through 2025-12 inclusive.
- Observation bucket: closed 5-minute data.
- Source: Binance public archive S3 inventory.
- Audit only: no market archive was downloaded.

## Availability

| Required input | Availability | Decision |
|---|---:|---|
| Perpetual mark 5m | 110/110 | Available |
| Index price 5m | 110/110 | Available |
| Premium index 5m | 110/110 | Available |
| Spot price 5m | 110/110 | Available |
| Funding schedule | 110/110 | Available |
| Perpetual executable bid/ask | 0/110 in the Development window | Hard blocker |
| Spot executable bid/ask | No monthly archive category | Hard blocker |
| Perpetual depth | No monthly archive category | Hard blocker |
| Spot depth | No monthly archive category | Hard blocker |

The available price and funding archives total 107,569,115 bytes (102.59 MiB),
so local disk capacity is not the blocker. The public perpetual bookTicker
archive exists historically but its latest core-symbol sample ends in 2024-04,
before the frozen Development window.

## Architectural Boundary

The frozen signal uses executable perp and spot mids, and its capacity gate
requires both-leg depth evidence. OHLC, mark, index, premium, trades or
aggregate trades cannot be substituted for historical BBO/depth after the
candidate was frozen. Such a substitution would alter the test rather than
complete it.

No V4, collector, runtime, exchange, service, timer, configuration or capital
path was changed. The candidate stays sealed with zero outcome runs.

## Reopen Condition

Reopen this exact candidate only when a point-in-time historical source can
provide synchronized spot/perpetual executable bid/ask and both-leg depth over
an approved Development window. A candle-mid proxy requires a new candidate
and explicit operator approval; it cannot inherit this seal.

## Evidence

- Machine report: `research_lab/reports/basis_data_readiness_audit_v1_20260817.json`
- Report file SHA-256: `70012fce4d46f9703d0258c36ebde8ba7c3c6f5a8e9665f4d189211808396d67`
- Canonical payload SHA-256: `f2d9b917881360c8f88ac245b378a5e3f0bb5c033440195c01c96d5f6e33d7a5`
