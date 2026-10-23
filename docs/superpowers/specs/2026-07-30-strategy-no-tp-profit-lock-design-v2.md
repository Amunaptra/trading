# Strategy Exit Policy V2 - No-TP Dynamic Profit-Lock

**Date:** 2026-07-30  
**Status:** IMPLEMENTATION_BASELINE - disabled until validation evidence and operator enablement  
**Scope:** `strategy_layer` plan contract and `execution_layer_v4` exit lifecycle  
**Supersedes:** `2026-07-30-strategy-no-tp-profit-lock-design.md`

## 1. Decision

V4 may manage an eligible strategy position without fixed TP orders, but only
when the entry-time plan carries a recognized and immutable exit-policy
snapshot. The exchange always receives the initial hard stop immediately.
Dynamic profit-lock remains the only normal stop-update owner.

The original TP geometry is retained in the plan. It is used for:

- entry economics and plan identity;
- fixed-TP counterfactual measurement;
- a frozen fail-safe exit-policy fallback.

TP fields are not nulled in the queue adapter.

## 2. Current live facts

- `strategy_v4_source.enabled=true`.
- `sweep_reclaim_fvg_v2`, `breakout_acceptance_continuation_v1`, and
  `breakout_failure_range_reversal_v1` are Binance Futures Demo execution
  sources.
- New strategy plans use `StrategyPlanV2`; TP geometry is currently mandatory
  in plan identity and queue validation.
- Persistent excursion state already exists at
  `execution_layer_v4/runtime/profit_lock_peaks.json`, schema
  `profit_lock_excursions_v2`.
- Live V4 recognizes the `1h` profit-lock profile. The local worktree must not
  regress that live fix.

## 3. Ownership

### Strategy layer

The strategy layer owns and freezes the intended exit behavior:

- `exit_policy_id`;
- `exit_policy_version`;
- `exit_policy` parameter snapshot;
- fixed TP reference geometry;
- position time-stop semantics.

These fields are part of `plan_id` and `execution_identity`.

### V4

V4 validates and executes the frozen policy. V4 does not infer exit behavior
from an engine name and does not invent strategy invalidation or time-stop
rules after fill.

### Profit-lock mirror

`profit_lock_mirror_once.py` remains the single normal stop-update owner. Its
verified-replace, keep-old-until-verified, rejected-algo recovery, emergency
close, monotonic stop, and exchange-write lifecycle invariants remain intact.

## 4. Plan contract

`StrategyPlanV2` adds:

```text
exit_policy_id: str
exit_policy_version: str
exit_policy: dict
```

Supported policies:

```text
fixed_tp_v1
profit_lock_trail_v1
```

Missing policy fields normalize to `fixed_tp_v1` only for legacy/non-strategy
plans. Every new StrategyPlanV2 producer must emit the fields explicitly.

`profit_lock_trail_v1` snapshot contains at minimum:

```json
{
  "activation_r": 1.0,
  "min_stop_step_r": 0.1,
  "floor_tiers": [],
  "atr": {"period": 14, "timeframe": "1h", "mult": 1.65},
  "mfe_giveback": {"starts_at_r": 4.0, "lock_ratio": 0.7},
  "time_stop": {
    "no_progress_bars": 8,
    "min_progress_r": 0.5,
    "action": "close"
  },
  "manager_stale_seconds": 150,
  "stale_fallback": "fixed_tp_v1"
}
```

Parameters are provisional and carry `validated=false` in config until replay
and Demo evidence exist.

## 5. Queue and protection behavior

`build_v4_queue_once.py`:

- verifies the policy fields through plan identity;
- preserves `tp1`, `tp2`, RR, and economic fields;
- rejects unknown policy IDs;
- carries the complete policy snapshot into the V4 source plan.

`protect_position_once.py`:

- `fixed_tp_v1`: hard SL plus existing TP1/TP2 behavior;
- healthy `profit_lock_trail_v1`: hard SL only;
- unknown, disabled, unvalidated, disallowed, or stale trail manager:
  hard SL plus the frozen `fixed_tp_v1` fallback.

No-TP protection is allowed only when all conditions hold:

- Binance Demo strategy source contract is valid;
- `strategy_trail.enabled=true`;
- `strategy_trail.validated=true`;
- strategy version is in the explicit allowlist;
- `apply_stop_update_enabled=true`;
- `profit_lock_mirror.apply_stop_update=true`;
- the profit-lock runtime and service health are fresh.

`protect_position_once.py` evaluates this fallback independently on every
protection cycle. A stopped/stale mirror therefore cannot silently leave a new
or existing trail-policy position dependent only on the original stop.

## 6. Excursion state

No second trail-state file is created. Existing
`profit_lock_peaks.json` is upgraded additively to
`profit_lock_excursions_v3`.

The execution-identity record separates:

- mark-observed peak/MAE;
- last-closed-bar peak/MAE;
- effective peak used by trail;
- peak source and event time;
- entry time and last processed closed-bar time;
- observation count and last-seen time.

Existing v2 records remain readable telemetry but are not used as a control
peak until refreshed for the currently open exchange position.

Only closed collector bars whose close time is at or before the decision
event-time may update the bar-derived peak. Exchange position truth remains
authoritative.

## 7. Trail calculation

For an eligible policy:

```text
risk_abs = abs(entry - initial_stop)
peak_r = favorable_move(entry, effective_peak) / risk_abs
floor_r = highest frozen floor tier reached by peak_r
atr_stop_price = effective_peak +/- atr_mult * ATR
atr_stop_r = signed_r(entry, atr_stop_price, initial_stop)
giveback_r = peak_r * lock_ratio when peak_r >= starts_at_r
candidate_r = max(current_stop_r, floor_r, atr_stop_r, giveback_r)
```

The short calculation is price-symmetric. The final price is tick-quantized in
the protective direction, must remain on the valid side of current closeable
price, and must improve by at least `min_stop_step_r`.

The trail does not activate below `activation_r`.

## 8. Time-stop

Position age is measured from the exchange-confirmed fill time using closed
1h bars. The action is executed only from the frozen plan policy:

```text
closed_bar_age >= no_progress_bars
and effective_peak_r < min_progress_r
```

For policy v1, `action=close` means a reduce-only market close through the
existing V4 close path. The event records policy ID, plan identity, age,
peak-R, fee estimate, and exchange acknowledgement.

## 9. Measurement and attribution

Every trail-policy entry produces two result tracks from the same entry:

- actual Demo lifecycle;
- counterfactual `fixed_tp_v1` lifecycle.

The counterfactual ledger uses point-in-time collector bars and conservative
same-bar ordering when stop and target are both touched. It reports per engine:

- net USDT and net R after fee/slippage;
- MFE, MAE, realized-R, and giveback-R;
- fixed-TP versus trail delta;
- premature stop-out rate;
- manager-stale fallback count;
- time-stop count;
- spread and liquidity at entry/exit.

Changing entries and exits simultaneously is not accepted as exit-policy
evidence. Results are grouped by exact strategy version and exit-policy ID.

## 10. Rollout

1. Synchronize the two drifted V4 files from the current live baseline.
2. Implement policy contract and tests with `strategy_trail.enabled=false`.
3. Deploy disabled code after USB restore point; prove legacy exchange behavior
   is unchanged.
4. Run trail recommendations and fixed-TP counterfactuals in shadow mode with
   no exchange-write effect.
5. Select one strategy version using its MFE/MAE and runner distribution.
6. After explicit operator approval, set that one version in the Demo
   allowlist and set `validated=true`.
7. Prove natural funnel and exchange protection:
   plan -> order intent -> submitted -> filled -> one hard stop -> trail update
   -> verified replacement -> closed sync.
8. Expand one engine at a time. Real capital remains out of scope.

The architectural prior is to evaluate a continuation engine before the range
reversal engine, but this is not evidence. Engine selection is made from the
paired measurement.

## 11. Rollback

Immediate rollback:

```text
profit_lock_mirror.strategy_trail.enabled=false
```

This forces recognized plans to their frozen `fixed_tp_v1` fallback without
changing entry strategy authority.

Full rollback restores the USB restore point, compiles/tests all affected
files, restarts V4 strategy/protection services, and verifies Binance Demo
open positions and protection orders.

## 12. Required tests

- policy fields change plan and execution identity;
- unknown/malformed policy fails closed;
- TP geometry remains intact through queue adaptation;
- disabled/unvalidated/disallowed/stale trail falls back to fixed TP;
- healthy trail submits exactly one hard stop and zero TP orders;
- full position is protected after partial fill growth;
- 1h profile remains recognized;
- v2 excursion state migrates without becoming an unverified control peak;
- closed-bar peak update is lookahead-free and restart-stable;
- long/short trail symmetry, tick rounding, monotonicity, activation, and step;
- time-stop uses exchange fill time and frozen plan policy;
- new stop is verified before old stop cancellation;
- legacy LLM/Shadow/V4 fixed-TP behavior is unchanged;
- paired counterfactual ledger is deterministic and fee-aware.

Imza: OpenAI Codex
