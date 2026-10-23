# ADR-051 - Demo-only minimum expansion threshold 0.28

Status: Operator approved on 2026-08-15

## Context

From 21:46 through approximately 02:04, 659 successful/NORMAL live Pilot
cycles produced two ARMED candidates but no trigger, intent or execution.
Read-only exact-chain ablation identified the 15m minimum expansion threshold
as the only single filter that changed intent production in the bounded recent
window.

At the existing 0.30 threshold no intent formed. At 0.28 one XRPUSDT SHORT
formed while all other setup, trigger and lifecycle controls remained binding.
The later path did not touch its frozen stop and measured approximately +3.83R
MFE, -0.74R MAE and +2.35R at the audit mark. This is diagnostic evidence, not
profitability or promotion evidence.

A five-day point-in-time sensitivity run produced 51 intents at 0.30 and 54 at
0.28, an increase of three intents (about 5.9%).

## Decision

For new Binance Futures Demo intents only, change
`min_expansion_percent` from 0.30 to 0.28.

The architecture contract advances to revision 1.2.2 and contains the explicit
operator exception `DEMO_EXPANSION_THRESHOLD_028`. The Pilot config version is
advanced so new intent provenance identifies the changed threshold.

## Unchanged controls

- Context, regime and timeframe ownership
- All other setup and trigger thresholds
- Risk/notional/session-loss limits
- Allowed leverage values 10 and 20
- IOC and final execution-cost policy
- V4 entry, protection, reconciliation and trailing ownership
- Collector implementation and data ownership
- Real-money execution remains forbidden

## Verification

- Contract rejects any expansion value other than the approved 0.28.
- Boundary regression accepts 0.28 and rejects 0.2799.
- Full Pilot and V4 post-fill suites must pass locally and live.
- Deploy requires a flat-account preflight, live SHA parity and successful
  NORMAL cycles with exchange evidence.

## Rollback

While exchange-confirmed flat, restore the prior config, architecture contract,
validator, tests and ADR from the deployment backup; rerun both suites and
restart only the Pilot readiness timer/service. V4 and Collector remain active.
