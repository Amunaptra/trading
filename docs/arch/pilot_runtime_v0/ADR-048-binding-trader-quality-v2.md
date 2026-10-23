# ADR-048 — Binding trader-quality v2 continuation blocks

## Status

Accepted and deployed to Binance Futures Demo for new intents on 2026-08-13.

## Problem

`TREND_PULLBACK_V0` implemented direction, trend persistence, volatility,
expansion, absolute pullback depth, a relative-volume ceiling, local reclaim
and one-bar ROC. This was mechanically valid but did not fully implement the
architecture's mandatory pullback `momentum reset` and trigger `momentum
recovery + participation` blocks. The natural AVAXUSDT SHORT exposed the gap:
the setup passed after a 1.6957% impulse with only a 0.0941% pullback and had no
meaningful continuation room.

## Decision

New intents use strategy version `trend-pullback-v0-trader-quality-v2` and
feature snapshot version `trader-quality-v2`. The following are binding,
non-compensating requirements rather than a global indicator score:

- 5m RSI(14): SHORT requires RSI >= 30; LONG requires RSI <= 70.
- 15m pullback/expansion ratio >= 0.10.
- 15m distance from EMA(20), normalized by ATR(14), <= 2.5 ATR.
- 15m structural continuation room / initial risk >= 0.75R.
- 5m directional ROC acceleration >= 0.
- 5m trigger relative volume over 12 bars >= 0.50.

Existing absolute expansion, pullback, volume, structure, reclaim, body and ROC
requirements remain. A failed critical block cannot be offset by another
indicator. Context labels remain the frozen direction/trendiness/volatility
model; exhaustion is a strategy eligibility measurement, not a new regime
label.

## Version and open-position boundary

The already-open AVAXUSDT position remains pinned to
`trend-pullback-v0-draft-1` and `trend-pullback-v0-v4-trail-v1`. This deploy
does not migrate its strategy, risk, stop or exit policy. Only new intents can
carry trader-quality-v2.

## Evidence

Point-in-time AVAX replay is rejected by multiple independent binding blocks:

- pullback/expansion `0.0555 < 0.10`;
- RSI `25 < 30` for a new SHORT;
- ATR extension `2.9039 > 2.5`;
- continuation room `0.10R < 0.75R`;
- trigger relative volume `0.0320 < 0.50`.

Local and live Pilot suites pass 137/137; focused V4 Pilot tests pass 6/6.
The post-deploy full live cycle completed successfully. Existing AVAX exposure
remained `-15`, with exchange-resident reduce-only STOP_MARKET quantity 15 at
6.433.

## Rollback

Do not roll back strategy/runtime code while the AVAX position is open. After
exchange-confirmed flat state, restore the files under
`/srv/ai-server/trading/backup/trader_quality_v2_20260813_220000`, rerun both
test suites and one complete Demo cycle.
