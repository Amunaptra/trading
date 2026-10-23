# B3 Range Shock Reversion V0 — Preregistration Decision V1

Status: **FROZEN BEFORE OUTCOMES — DEVELOPMENT NOT YET READ**  
Hypothesis: `HYP-RSR-0001-V0`  
Strategy: `simple_indicator_benchmark_range_shock_reversion_b3_v1`

## Resolved architecture decision

`ADX14_(t-1) < 20` is not promoted to a global/live router truth. It is a
falsifiable, preregistered condition of this one research hypothesis.
`RSR_CONTEXT_PRIMARY` (`B3-RANGE`) alone may issue the Development decision;
`RSR_RAW_DIAGNOSTIC` (`B3-RAW`) is diagnostic and can never replace it after
outcomes.

The frozen Feature Engine `shock.*` family remains unchanged. B3's event
statistic is deliberately separate:

```text
r_t = ln(C_t / C_(t-1))
sigma_prev = population_std(r_(t-168) ... r_(t-1)), ddof=0
rsr.signed_return_sigma_1h_168 = r_t / sigma_prev
rsr.extreme_event = abs(metric) >= 3.0
```

It is not called a z-score because the reference mean is not subtracted.
Ownership is `benchmark:B3_RSR_V0`, scope is `research_only`, and it is not a
shared reusable feature. Canonical return, ADX14, ATR14 and `shock.*` remain
Feature Engine-owned. If another independent consumer later requires this
168h statistic, it must be promoted as a new versioned shared capability.

Canonical `shock.state` is overlap telemetry, not a B3 veto. This changes no
live router behavior. Any later live expert would separately require explicit
`shock_compatible=true` authority; research success cannot grant it.

## Frozen hypothesis

- Closed 1h core-10 bars; minimum 170 consecutive closed bars and valid
  canonical ADX14/ATR14.
- Primary: extreme event plus `ADX14_(t-1) < 20`.
- Negative extreme -> LONG; positive extreme -> SHORT.
- Entry at the immediately following 1h open. If that open has already
  reached/passed the pre-shock close target, no campaign is created.
- Target is `C_(t-1)`. Stop is `1.5 * ATR14_t` from entry. Maximum hold is 12
  held closed 1h bars, followed by a next-open time exit.
- One campaign per symbol, no overlap, pyramiding, cooldown or opposite-signal
  exit. Same-bar stop/target is adverse-first.
- Exact barrier fills inherit the B1/B2 OHLC benchmark convention and are
  reported as a model limitation, not as live fill evidence.

`3.0`, `ADX20`, `1.5 ATR` and `12h` are preregistered engineering choices,
not published crypto optima.

## Non-duplication

Retired RangeReversionV0 used `RANGING+NORMAL`, EMA48/ATR extension, RSI
extreme/recovery and structural boundaries, and failed its capacity gate at
`n=16`. B3 instead tests immediate contrarian response to a discrete extreme
displacement. It has no RSI/EMA recovery, volatility-state gate or structure
gate, so it is a new mechanism and hypothesis rather than tuning of the
retired motor.

## Development gate

Primary requires at least 100 completed campaigns and at least six symbols
with five campaigns each. It must also satisfy gross mean `>0`, BASE mean
`>=+5 bp`, STRESS mean `>=0`, LEGACY26 mean `>=0`, a 10,000-resample
seven-calendar-day whole-portfolio block-bootstrap 90% BASE lower bound `>0`,
and the frozen symbol-concentration gate. Low sample size is
`INCONCLUSIVE_LOW_N`; no threshold relaxation is permitted. Validation and
Holdout remain closed.

Bootstrap blocks are seven-calendar-day intervals anchored at Development
`start_inclusive`; 10,000 resamples use deterministic seed `1701`. Symbol
concentration first sums BASE net bps per symbol, clips negative symbol totals
to zero, then divides the largest positive symbol total by the sum of all
positive symbol totals.

Authoritative machine-readable contract:
`B3RangeShockReversionSpecV1.json`.
