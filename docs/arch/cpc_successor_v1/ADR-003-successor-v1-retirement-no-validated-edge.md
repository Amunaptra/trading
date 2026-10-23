# ADR-003 — cpc_successor_v1 natural-entry authority retired: no validated edge

Status: ACCEPTED (operator decision 2026-10-21)

## Context

`cpc_successor_v1` was built from 2026-10-01 as CPC V7's replacement
(CPC V7 itself retired the same day, FALSIFIED_VALIDATION, PF 1.069 < 1.15
threshold). Over three weeks it progressed from a zero-authority skeleton
through Coverage32→Coverage64→full-universe (522 symbols) scanning to
ACTUAL ACTIVE_DEMO order placement, and generated 148+ dated research
reports (`research_lab/reports/successor_*.md`, 2026-10-09→10-12 alone)
testing entry/exit/context/flow/geometry hypotheses — none promoted to
live, each cleanly rejected under the project's own FalsifiabilityCard
discipline (`FalsifiabilityCardV1.yaml`, `FalsifiabilityCardV2-entry-window.yaml`).

On 2026-10-21 the operator granted full redesign authority after Codex's
extensive hypothesis-testing produced no working fix (quote: "Codex'in
koyduğu tüm kural ve limitleri kaldırıyorum ... ne gerekiyorsa yap"). Two
stabilization phases were built and deployed same day:

- **Faz 1**: per-trade risk ceiling (`per_trade_risk_ceiling_usdt=2.0`,
  `successor_risk_sizing_v1.py`) + `evaluate_strategy_health()` circuit
  breaker wired into live admission (`successor_strategy_health_gate_v1.py`).
- **Faz 2**: `auto_quarantine_unresolved_resets()` — found and fixed a live
  unprotected symbol (ZKUSDT) in the same `ACCOUNT_RESET_UNRESOLVED` state
  as the BOME incident, with no automatic detection previously in place.

Both were live-verified working as designed: the circuit breaker triggered
QUARANTINED within hours of deployment (rolling expectancy -0.081R,
drawdown 6.29R > 5R envelope on the real last-20-trade window) — and stayed
quarantined, because closing the loop requires a NEW closed trade, which
cannot happen while blocked. Investigating this deadlock led to the
operator directly asking the load-bearing question: pausing and resuming
cyclically does not fix anything if the entry logic itself has no edge —
so does it?

## Evidence reviewed before this decision

- **Full natural-closed cohort** (`closed_trades.jsonl`,
  `reporting_cohort_id=="cpc_successor_v1"`, `evaluation_reason=="NATURAL_PROTECTED"`,
  n=713 as of 2026-10-21): win rate 50.1% (357/713), **net -79.721 USDT**,
  average `realized_r` only +0.0365 — a raw edge too thin to survive
  transaction costs, not a large negative-edge signal, but not a positive
  one either.
- **"Late entry" hypothesis** (user's own, tested independently this
  session): `entry_overshoot_r` — how far past the original breakout level
  the fill occurred — shows essentially zero relationship to outcome across
  the same n=713: win-group mean 0.267 vs loss-group mean 0.260; quartile
  loss rates 49.4/50.0/52.8/48.3% (no monotonic trend); Pearson r=0.029,
  Spearman ρ=0.012. Rejected.
- **EXPLOSION alternative signal** (pre-existing, independent momentum
  lane, tested 2026-10-10 against the successor's own forward framework,
  `successor_explosion_frozen_forward_review_20261010.md`): all three
  variants' FRESH/EXTENDED, Long/Short combinations are flat-to-negative
  gross/stressed R, except one unstable point estimate (c1 FRESH Long
  +0.20R, 95% CI [-0.55,+0.66]R, n=20, 4/6 negative blocks) that the
  report's own authors declined to call edge. Explicitly titled "no
  validated replacement."
- **Funding-carry + platform hypotheses** (prior session, per project
  memory `v4-llm-loss-forward-test`): "200 USDT'de hiçbir edge sınıfı
  anlamlı kâr üretmiyor" (no hypothesis class produces meaningful profit at
  200 USDT scale).
- **Liquid-10-symbol universe** (tested this session): of the n=713 trades,
  only 12 (1.7%) were ever on a top-10-liquidity symbol (AVAX 5, SOL 3,
  XRP 2, DOGE 1, ADA 1; BTC/ETH/BNB/LINK/TON: zero) — the entry contract's
  own structural thresholds almost never admit majors. The n=12 sample
  shows the same ~50% win rate; too small to draw a conclusion, but no
  evidence of improvement, and narrowing the universe would only slow the
  same process down (fewer signals/week), not fix it.

Four independent lines of research (internal entry-timing variations,
EXPLOSION, funding-carry, universe composition), across three weeks and
150+ reports, found no validated, statistically defensible edge anywhere
in or adjacent to this decision contract.

## Decision

`cpc_successor_v1`'s natural-entry authority is retired. This is NOT a
claim that no profitable strategy can exist on this infrastructure — it is
specifically a finding that this entry/selection logic (closed-5m
breakout/retest-reclaim continuation, admitted via regime/extension/room
structural gates) has not shown a defensible edge after the most thorough
testing this project has done on any single idea.

## What changes

- `execution_layer_v4/config/successor_demo_activation_v2.json`:
  `orders_enabled=false`, `mode="RETIRED_NO_EDGE_20261021"`. Verified live:
  consumer status `ENTRY_DISABLED_RECOVERY_ONLY`. Zero open positions at
  retirement time (clean cutover, nothing to unwind).
- Successor-only containers stopped (`docker stop`, restart
  policy `unless-stopped` so they stay down across host restarts):
  `ix-trading-entry-v2-feed-1`, `ix-trading-successor-sweep-1`,
  `ix-trading-successor-capture-1`.
- Backup: `backups/cpc_successor_v1_retirement_20261021T184506Z/`
  (activation config, both sqlite ledgers, consumer status snapshot).

## What does NOT change (explicit operator boundary)

- `execution_layer_v4` V4 core (manager, lifecycle, protection, profit-lock,
  symbol-settings, sync, UI) — untouched. These serve all engines, not just
  this one, and keep managing any future position regardless of which
  engine opens it.
- Collector / shared-public-capture / liquidation-collector / basis-forward
  — untouched. Shared market-data infrastructure.
- `run_manage_once.sh`'s own supervision loop — untouched; it will keep
  relaunching the (now permanently dormant, zero-authority) consumer
  process every ~10s. This is harmless and avoided editing shared V4
  process-management code to keep this change scoped to the successor
  engine alone.
- All Faz1/Faz2 risk-sizing, circuit-breaker and auto-quarantine code,
  tests, and the research archive (148+ reports) — kept, not deleted. They
  are reusable infrastructure for whatever is built next, and the rejected
  hypotheses are a durable record of what not to re-test.

## Falsification

This retirement should be revisited, with a new ADR, if either:

- a genuinely new entry idea (not a variation already covered by the 148+
  rejected hypotheses, EXPLOSION, or funding-carry) is proposed and passes
  its own pre-registered falsifiability test, or
- a structural review concludes the n=713 cohort's near-zero edge was
  itself an artifact of a fixable implementation defect rather than the
  entry logic's true economic character — not asserted here; not found in
  this review.

## Operator seal

Signature: given in direct conversation, 2026-10-21 — "bu motoru paketle ve
kaldır execute v4 ve collector katmanlarına dokunma sadece motoru paketle
ve kaldır gerekirse paketi geri açarız bir gün ama sanmam sonrasında basit
ama becerikli bir indikatör motoru üstünde çalışalım".

Recorded by: Claude (Sonnet 5), 2026-10-21.
