# ADR-047 — Demo execution universe expanded for natural-fill evidence

Date: 2026-08-13
Status: OPERATOR APPROVED
Architecture revision: 1.2.1 over source document v1.2

## Problem

The frozen three-symbol Pilot produced no new natural fill during three days of
observation. Execution remained enabled and healthy, but opportunity density
was too low to validate fill, protection and outcome telemetry in useful time.

## Decision

Expand the Binance Futures demo observation/execute universe to ten liquid
perpetual contracts:

`BTCUSDT, ETHUSDT, SOLUSDT, XRPUSDT, DOGEUSDT, BNBUSDT, LINKUSDT, ADAUSDT, AVAXUSDT, SUIUSDT`.

Selection evidence is the intersection of the live collector universe,
Binance demo `TRADING` USD-M perpetual contracts and active production 24-hour
quote volume on 2026-08-13. Short-lived volume leaders were excluded from the
durable Pilot scope.

## Preserved boundaries

- `TREND_PULLBACK_V0`, 1h/15m/5m and LONG+SHORT are unchanged.
- All context, setup, trigger and execution-cost thresholds are unchanged.
- Maximum active positions and working entries remain one.
- Per-trade, session-loss, notional and leverage policies are unchanged.
- Collector code and selection policy are unchanged.
- V4 remains the only order/protection owner; environment remains demo.
- Phase-12 point-in-time research/promotion scope remains the original sealed
  BTC/ETH/SOL dataset. It is not silently widened or rewritten.

## Verification and rollback

The contract, configuration, runtime validators, JSON schemas and UI/API must
report the same ten-symbol execution scope. Live acceptance requires fresh
observations for all ten symbols, demo exchange settings readiness and no
collector or real-money write. Rollback restores the deployment backup and the
three-symbol revision atomically.
