# ADR-041 - Authorized synthetic Demo protection E2E

Status: ACCEPTED AND COMPLETED

Signature: `SYNTHETIC_DEMO_SOL_SL_TP_TRIGGER_E2E_PASS`

## Authorization and scope

Operator explicitly authorized a synthetic execute on BTC/ETH/SOL to avoid
waiting for another natural fill. Scope was Binance Futures Demo only, low
notional, diagnostic identity, mandatory final flat cleanup. This does not
change TREND_PULLBACK_V0 alpha thresholds or promotion eligibility.

## Evidence

- Placement run: SOLUSDT LONG 0.10, approximately 7.59 USDT notional. Both
  reduce-only exchange-resident STOP_MARKET and TAKE_PROFIT_MARKET appeared in
  openAlgoOrders. No trigger within 180 seconds; forced flat and cleanup passed.
- SL trigger run: SOLUSDT LONG 0.10. STOP_MARKET 75.88 reached FINISHED,
  position became flat, remaining TP canceled, final open algo count zero.
- TP trigger run: SOLUSDT SHORT 0.10. TAKE_PROFIT_MARKET 75.84 reached FINISHED,
  position became flat, remaining SL canceled, final open algo count zero.

## Invariants

All actions used `syn*` diagnostic client IDs and append-only
`SyntheticDemoProtectionEventV1` telemetry. Every run ended with position zero
and open algo zero. Synthetic evidence proves V4/Binance mechanics, not alpha
edge, natural-fill frequency, or small-live readiness.
