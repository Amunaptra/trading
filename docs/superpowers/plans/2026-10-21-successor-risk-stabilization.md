# Successor Risk Stabilization (Faz 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stop a few wide-stop trades from dominating total losses, and add an
automatic circuit breaker that pauses new entries when the rolling closed-trade
record turns net-negative, in the live `cpc_successor_v1` Binance Futures Demo
execution path — without touching strategy/entry logic itself.

**Architecture:** Two small, pure, additive-only functions wired into
`execution_layer_v4/successor_demo_consumer_v2.py`'s existing admission gates.
Neither function can ever grant more size or authority than today's behavior —
each can only narrow (cap notional down, or block new entries). No new
exchange request shape, no change to entry/exit/protection logic.

**Tech Stack:** Python 3, `decimal.Decimal` for all money/price math, stdlib
`unittest`, existing `importlib.util.spec_from_file_location` test-loading
pattern already used by this codebase's `tests/` suite.

## Global Constraints

- Every change is **restriction-only**: it may only reduce notional below
  `selected_notional_usdt` or block new-entry admission — never increase
  size or grant authority beyond what today's code already allows.
- All money/price arithmetic uses `decimal.Decimal`, never `float`.
- No change to entry/exit/protection/profit-lock logic, order types, or the
  3 currently open positions' management. Only new-candidate admission is
  affected.
- Follow this repo's existing test-loading conventions exactly (see Task 1
  and Task 3 for the two patterns already in use in
  `execution_layer_v4/tests/`).
- Reference design: `docs/superpowers/specs/2026-10-21-successor-risk-stabilization-design.md`.

---

## Task 1: Per-trade risk-ceiling sizing function

**Files:**
- Create: `execution_layer_v4/src/successor_risk_sizing_v1.py`
- Test: `execution_layer_v4/tests/test_successor_risk_sizing_v1.py`

**Interfaces:**
- Produces: `compute_capped_notional(selected_notional_usdt, entry_reference, stop_price, risk_ceiling_usdt) -> Decimal`.
  Raises `ValueError('entry_reference_must_be_positive')` if `entry_reference <= 0`.
  Raises `ValueError('stop_distance_must_be_nonzero')` if `stop_price == entry_reference`.
  Otherwise returns `min(Decimal(selected_notional_usdt), Decimal(risk_ceiling_usdt) / stop_distance_pct)`
  where `stop_distance_pct = abs(entry_reference - stop_price) / entry_reference`.

- [ ] **Step 1: Write the failing tests**

Create `execution_layer_v4/tests/test_successor_risk_sizing_v1.py`:

```python
"""Per-trade risk-ceiling sizing: additive-only, can only cap notional down."""
from decimal import Decimal
import unittest

from execution_layer_v4.src.successor_risk_sizing_v1 import compute_capped_notional


class NarrowStopUnchangedTests(unittest.TestCase):
    def test_narrow_stop_leaves_selected_notional_unchanged(self):
        # RLC-like stop distance: 0.63% -> risk-limited notional (2/0.0063≈317)
        # is far above the selected 100, so the cap never binds.
        result = compute_capped_notional('100', '100', '99.37', '2.0')
        self.assertEqual(result, Decimal('100'))


class WideStopCappedTests(unittest.TestCase):
    def test_wide_stop_caps_notional_to_risk_ceiling(self):
        # GTC-like stop distance: 6.61% -> risk-limited notional = 2/0.0661.
        result = compute_capped_notional('100', '100', '93.39', '2.0')
        expected = Decimal('2.0') / (Decimal('6.61') / Decimal('100'))
        self.assertEqual(result, min(Decimal('100'), expected))
        self.assertLess(result, Decimal('100'))

    def test_capped_notional_times_stop_pct_approximately_equals_ceiling(self):
        result = compute_capped_notional('100', '100', '93.39', '2.0')
        stop_pct = Decimal('6.61') / Decimal('100')
        self.assertAlmostEqual(float(result * stop_pct), 2.0, places=6)

    def test_short_side_wide_stop_also_caps(self):
        # Short: stop ABOVE entry. Same 6.61% distance, opposite direction.
        result = compute_capped_notional('100', '100', '106.61', '2.0')
        self.assertLess(result, Decimal('100'))


class InvalidInputTests(unittest.TestCase):
    def test_zero_stop_distance_raises(self):
        with self.assertRaises(ValueError) as ctx:
            compute_capped_notional('100', '100', '100', '2.0')
        self.assertEqual(str(ctx.exception), 'stop_distance_must_be_nonzero')

    def test_nonpositive_entry_raises(self):
        with self.assertRaises(ValueError) as ctx:
            compute_capped_notional('100', '0', '99', '2.0')
        self.assertEqual(str(ctx.exception), 'entry_reference_must_be_positive')


if __name__ == '__main__':
    unittest.main()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest execution_layer_v4/tests/test_successor_risk_sizing_v1.py -v`
(If `pytest` is unavailable in this environment, use:
`python -m unittest execution_layer_v4.tests.test_successor_risk_sizing_v1 -v`)
Expected: FAIL/ERROR — `ModuleNotFoundError: No module named 'execution_layer_v4.src.successor_risk_sizing_v1'`.

- [ ] **Step 3: Write the minimal implementation**

Create `execution_layer_v4/src/successor_risk_sizing_v1.py`:

```python
"""Caps per-trade notional so $ risk at the original stop cannot exceed a
fixed ceiling, regardless of how wide or narrow that trade's stop distance
is. Restriction-only: the result can never exceed selected_notional_usdt —
it can only reduce it. Does not read live state, does not place orders.
"""
from decimal import Decimal


def compute_capped_notional(selected_notional_usdt, entry_reference, stop_price, risk_ceiling_usdt):
    selected = Decimal(str(selected_notional_usdt))
    entry = Decimal(str(entry_reference))
    stop = Decimal(str(stop_price))
    ceiling = Decimal(str(risk_ceiling_usdt))
    if entry <= 0:
        raise ValueError('entry_reference_must_be_positive')
    stop_distance_pct = abs(entry - stop) / entry
    if stop_distance_pct == 0:
        raise ValueError('stop_distance_must_be_nonzero')
    risk_limited_notional = ceiling / stop_distance_pct
    return min(selected, risk_limited_notional)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest execution_layer_v4/tests/test_successor_risk_sizing_v1.py -v`
Expected: 5 tests, all PASS.

- [ ] **Step 5: Commit**

```bash
git add execution_layer_v4/src/successor_risk_sizing_v1.py execution_layer_v4/tests/test_successor_risk_sizing_v1.py
git commit -m "feat(successor): add per-trade risk-ceiling sizing function

Pure, additive-only: caps notional so dollar risk at the original stop
cannot exceed a fixed ceiling, regardless of stop distance. Never
increases size above selected_notional_usdt.

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_015X3FvP6esPbdAmuAt3kyYs"
```

---

## Task 2: Wire the risk ceiling into the live consumer

**Files:**
- Modify: `execution_layer_v4/successor_demo_consumer_v2.py:17` (imports), `:207` (notional computation)
- Modify: `execution_layer_v4/config/successor_demo_activation_v2.json:14` (add new field)
- Test: `execution_layer_v4/tests/test_successor_entry_safety_independent_v2.py` (extend)

**Interfaces:**
- Consumes: `compute_capped_notional` from Task 1.
- Produces: `Consumer`'s notional computation at line 207 now reads
  `policy['per_trade_risk_ceiling_usdt']` in addition to
  `policy['selected_notional_usdt']`.

- [ ] **Step 1: Write the failing test**

Open `execution_layer_v4/tests/test_successor_entry_safety_independent_v2.py`.
Add `per_trade_risk_ceiling_usdt='2.0'` to the `policy` dict inside
`preparation_owner()` (around line 25-28), so it reads:

```python
        policy=dict(mode='ACTIVE_DEMO',orders_enabled=True,selected_notional_usdt='100',
            per_trade_risk_ceiling_usdt='2.0',
            round_trip_slippage_allowance_bp='6',max_quote_age_ms=2000,
            max_entry_adverse_band_bp=3,max_demo_spread_bp=20,max_public_demo_basis_r='.25',
            liquidation_buffer_r='1')
```

Then add this new test class at the end of the file (before `if __name__=='__main__':`).
`RiskCeilingWiringTests` subclasses `IndependentSafetyTests` to reuse its
`preparation_owner()` fixture method — `unittest` will also re-run every
inherited `IndependentSafetyTests` test method under this subclass name,
which is expected and fine (they must still pass unchanged):

```python
class RiskCeilingWiringTests(IndependentSafetyTests):
    def test_wide_stop_plan_is_prepared_with_capped_notional_not_selected_notional(self):
        owner,plan,policy,prepared,future=self.preparation_owner()
        plan=dict(plan,entry_reference='100',stop_price='93.39')
        owner.activation=Mock(return_value=dict(policy))
        captured={}
        def fake_prepare_allocated_binding(**kwargs):
            captured['requested_notional_usdt']=kwargs['requested_notional_usdt']
            return prepared
        with patch.object(module,'milliseconds',return_value=1000),patch.object(module,'validate_activation'),\
                patch.object(module,'validate_signal_plan',return_value=[]),\
                patch.object(module,'account_facts',return_value=(set(),Decimal('1000'))),\
                patch.object(module,'prepare_allocated_binding',side_effect=fake_prepare_allocated_binding):
            owner.prepare_and_dispatch(plan,policy=policy,initial_reads=future)
        self.assertLess(Decimal(captured['requested_notional_usdt']),Decimal('100'))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest execution_layer_v4/tests/test_successor_entry_safety_independent_v2.py::RiskCeilingWiringTests -v`
Expected: FAIL — `KeyError: 'per_trade_risk_ceiling_usdt'` (policy dict used
inside `prepare_and_dispatch` doesn't have this key read anywhere yet, so the
captured notional will equal plain `selected_notional_usdt='100'`, failing
the `assertLess` — or a `KeyError` once Step 3 below is attempted prematurely;
confirm it fails with the CURRENT, unmodified `successor_demo_consumer_v2.py`,
i.e. `assertLess(Decimal('100'), Decimal('100'))` is False).

- [ ] **Step 3: Write the minimal implementation**

In `execution_layer_v4/successor_demo_consumer_v2.py`, change the import
block at line 17 from:

```python
from .src.successor_allocation_v2 import prepare_allocated_binding,account_facts
```

to:

```python
from .src.successor_allocation_v2 import prepare_allocated_binding,account_facts
from .src.successor_risk_sizing_v1 import compute_capped_notional
```

Then change line 207 from:

```python
        notional=Decimal(policy['selected_notional_usdt'])
```

to:

```python
        notional=compute_capped_notional(policy['selected_notional_usdt'],
            plan['entry_reference'],plan['stop_price'],policy['per_trade_risk_ceiling_usdt'])
```

Then in `execution_layer_v4/config/successor_demo_activation_v2.json`, add a
new field right after line 14 (`"selected_notional_usdt": "100",`):

```json
  "selected_notional_usdt": "100",
  "per_trade_risk_ceiling_usdt": "2.0",
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest execution_layer_v4/tests/test_successor_entry_safety_independent_v2.py -v`
Expected: ALL tests in the file PASS, including the new
`RiskCeilingWiringTests` tests AND every inherited `IndependentSafetyTests`
test (they must still pass with `per_trade_risk_ceiling_usdt='2.0'` added to
the fixture — narrow stop in those fixtures must leave notional at 100).

- [ ] **Step 5: Commit**

```bash
git add execution_layer_v4/successor_demo_consumer_v2.py execution_layer_v4/config/successor_demo_activation_v2.json execution_layer_v4/tests/test_successor_entry_safety_independent_v2.py
git commit -m "feat(successor): wire per-trade risk ceiling into live notional sizing

selected_notional_usdt (100) is now a ceiling, not the actual size: wide-stop
trades get their notional capped down so dollar risk at stop stays <=
per_trade_risk_ceiling_usdt (2.0). Narrow-stop trades are unaffected.

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_015X3FvP6esPbdAmuAt3kyYs"
```

---

## Task 3: Strategy-health data adapter

**Files:**
- Create: `execution_layer_v4/src/successor_strategy_health_gate_v1.py`
- Test: `execution_layer_v4/tests/test_successor_strategy_health_gate_v1.py`

**Interfaces:**
- Consumes: `evaluate_strategy_health` from `execution_layer_v4/strategy_health.py`
  (existing, signature: `evaluate_strategy_health(closed_trades, *, lookback_trades,
  min_expectancy_r, max_drawdown_r, min_sample) -> dict` with
  `closed_trades` rows needing `closed_at_ms` (int) and `net_r`).
- Produces: `natural_closed_trades(path) -> list[dict]` (each dict has
  `closed_at_ms` and `net_r` keys) and
  `strategy_health_state(root) -> dict` (the raw `evaluate_strategy_health`
  result, with `state` one of `NORMAL`/`QUARANTINED`/`INSUFFICIENT_SAMPLE`).

- [ ] **Step 1: Write the failing tests**

Create `execution_layer_v4/tests/test_successor_strategy_health_gate_v1.py`:

```python
"""Adapts live closed_trades.jsonl rows into evaluate_strategy_health()
inputs for the successor consumer's natural (non-synthetic), successor-only,
protection-verified closes. Restriction-only: callers may only use
state=='QUARANTINED' to BLOCK new entries, never to grant them.
"""
import json
from pathlib import Path
import tempfile
import unittest

from execution_layer_v4.src.successor_strategy_health_gate_v1 import (
    natural_closed_trades, strategy_health_state)


def write_jsonl(path, rows):
    with open(path, 'w', encoding='utf-8') as handle:
        for row in rows:
            handle.write(json.dumps(row) + '\n')


def closed_row(*, cohort='cpc_successor_v1', reason='NATURAL_PROTECTED',
                closed_at='2026-10-20T15:46:00.000000+00:00', realized_r='1.0'):
    return dict(reporting_cohort_id=cohort, evaluation_reason=reason,
        closed_at=closed_at, realized_r=realized_r)


class NaturalClosedTradesFilterTests(unittest.TestCase):
    def test_filters_out_non_successor_cohort_and_non_natural_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'closed_trades.jsonl'
            write_jsonl(path, [
                closed_row(),
                closed_row(cohort='v7'),
                closed_row(reason='SYNTHETIC_TEST'),
            ])
            rows = natural_closed_trades(path)
        self.assertEqual(len(rows), 1)

    def test_maps_realized_r_to_net_r_and_closed_at_to_closed_at_ms(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'closed_trades.jsonl'
            write_jsonl(path, [closed_row(closed_at='2026-10-20T15:46:00.000000+00:00', realized_r='1.5')])
            rows = natural_closed_trades(path)
        self.assertEqual(rows[0]['net_r'], '1.5')
        self.assertEqual(rows[0]['closed_at_ms'], 1792510600000 - 1792510600000 + rows[0]['closed_at_ms'])
        # closed_at_ms must be the correct epoch millisecond for the ISO timestamp above.
        from datetime import datetime, timezone
        expected = int(datetime(2026, 10, 20, 15, 46, 0, tzinfo=timezone.utc).timestamp() * 1000)
        self.assertEqual(rows[0]['closed_at_ms'], expected)

    def test_missing_file_returns_empty_list(self):
        rows = natural_closed_trades(Path('/nonexistent/closed_trades.jsonl'))
        self.assertEqual(rows, [])


class StrategyHealthStateTests(unittest.TestCase):
    def test_missing_closed_trades_file_is_insufficient_sample_not_normal(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = strategy_health_state(tmp)
        self.assertEqual(result['state'], 'INSUFFICIENT_SAMPLE')

    def test_losing_cohort_quarantines(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp) / 'execution_layer_v4' / 'runtime'
            runtime.mkdir(parents=True)
            rows = [closed_row(closed_at=f'2026-10-20T{15+i//60:02d}:{i%60:02d}:00.000000+00:00',
                                realized_r='-1.0') for i in range(20)]
            write_jsonl(runtime / 'closed_trades.jsonl', rows)
            result = strategy_health_state(tmp)
        self.assertEqual(result['state'], 'QUARANTINED')

    def test_winning_cohort_stays_normal(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp) / 'execution_layer_v4' / 'runtime'
            runtime.mkdir(parents=True)
            rows = [closed_row(closed_at=f'2026-10-20T{15+i//60:02d}:{i%60:02d}:00.000000+00:00',
                                realized_r='1.0') for i in range(20)]
            write_jsonl(runtime / 'closed_trades.jsonl', rows)
            result = strategy_health_state(tmp)
        self.assertEqual(result['state'], 'NORMAL')


if __name__ == '__main__':
    unittest.main()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest execution_layer_v4/tests/test_successor_strategy_health_gate_v1.py -v`
Expected: FAIL/ERROR — `ModuleNotFoundError: No module named 'execution_layer_v4.src.successor_strategy_health_gate_v1'`.

- [ ] **Step 3: Write the minimal implementation**

Create `execution_layer_v4/src/successor_strategy_health_gate_v1.py`:

```python
"""Adapts live closed_trades.jsonl rows into evaluate_strategy_health()
inputs for the successor consumer's natural, protection-verified closes.

Restriction-only: callers may use state=='QUARANTINED' to BLOCK new entry
admission. This module never grants authority and never reads or writes
anything except execution_layer_v4/runtime/closed_trades.jsonl.
"""
from datetime import datetime
from decimal import Decimal
import json
from pathlib import Path

from ..strategy_health import evaluate_strategy_health

LOOKBACK_TRADES = 20
MIN_EXPECTANCY_R = Decimal('0')
MAX_DRAWDOWN_R = Decimal('5')
MIN_SAMPLE = 10


def natural_closed_trades(path):
    path = Path(path)
    if not path.is_file():
        return []
    rows = []
    with path.open(encoding='utf-8') as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            if row.get('reporting_cohort_id') != 'cpc_successor_v1':
                continue
            if row.get('evaluation_reason') != 'NATURAL_PROTECTED':
                continue
            closed_at_ms = int(datetime.fromisoformat(row['closed_at']).timestamp() * 1000)
            rows.append(dict(closed_at_ms=closed_at_ms, net_r=row['realized_r']))
    return rows


def strategy_health_state(root):
    path = Path(root) / 'execution_layer_v4' / 'runtime' / 'closed_trades.jsonl'
    trades = natural_closed_trades(path)
    return evaluate_strategy_health(trades, lookback_trades=LOOKBACK_TRADES,
        min_expectancy_r=MIN_EXPECTANCY_R, max_drawdown_r=MAX_DRAWDOWN_R, min_sample=MIN_SAMPLE)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest execution_layer_v4/tests/test_successor_strategy_health_gate_v1.py -v`
Expected: 6 tests, all PASS.
(The `test_maps_realized_r_to_net_r_and_closed_at_to_closed_at_ms` test's
first `assertEqual` line is a tautology by construction — the real
assertion is the second `assertEqual` against the independently computed
`expected` epoch millisecond value.)

- [ ] **Step 5: Commit**

```bash
git add execution_layer_v4/src/successor_strategy_health_gate_v1.py execution_layer_v4/tests/test_successor_strategy_health_gate_v1.py
git commit -m "feat(successor): add strategy-health data adapter for closed_trades.jsonl

Filters to cpc_successor_v1's own natural, protection-verified closes and
adapts realized_r/closed_at into evaluate_strategy_health()'s net_r/
closed_at_ms contract. Pure read, no live-state mutation.

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_015X3FvP6esPbdAmuAt3kyYs"
```

---

## Task 4: Wire the strategy-health circuit breaker into live admission

**Files:**
- Modify: `execution_layer_v4/successor_demo_consumer_v2.py:17` (import), `:158-162` (`__init__` default), `:373-379` (`entry_authority_current`), `:492-494` (`cycle`)
- Test: `execution_layer_v4/tests/test_successor_entry_safety_independent_v2.py` (extend)

**Interfaces:**
- Consumes: `strategy_health_state` from Task 3.
- Produces: `Consumer.strategy_health` attribute (dict, same shape as
  `evaluate_strategy_health`'s return value), refreshed once per `cycle()`
  call under the write lock. `entry_authority_current()`'s natural
  (non-synthetic) branch now additionally requires
  `self.strategy_health.get('state') != 'QUARANTINED'`.

- [ ] **Step 1: Write the failing test**

Add this test class to the end of
`execution_layer_v4/tests/test_successor_entry_safety_independent_v2.py`:

```python
class StrategyHealthGateTests(IndependentSafetyTests):
    def test_quarantined_strategy_health_blocks_natural_entry_authority(self):
        owner,_,policy,_,_=self.preparation_owner()
        owner.activation=Mock(return_value=dict(policy))
        owner.strategy_health={'state':'QUARANTINED','reasons':['expectancy_below_floor']}
        self.assertFalse(owner.entry_authority_current(policy,False))

    def test_normal_strategy_health_does_not_block_natural_entry_authority(self):
        owner,_,policy,_,_=self.preparation_owner()
        owner.activation=Mock(return_value=dict(policy))
        owner.strategy_health={'state':'NORMAL','reasons':[]}
        self.assertTrue(owner.entry_authority_current(policy,False))

    def test_quarantine_never_blocks_the_synthetic_controlled_test_path(self):
        owner,_,policy,_,_=self.preparation_owner()
        owner.strategy_health={'state':'QUARANTINED','reasons':['expectancy_below_floor']}
        synthetic_policy=dict(policy,mode='CONTROLLED_DEMO_TEST')
        self.assertTrue(owner.entry_authority_current(synthetic_policy,True))

    def test_missing_strategy_health_attribute_does_not_block_entry(self):
        # Defensive default: a bare Consumer that never ran a cycle() yet
        # must not be falsely treated as quarantined.
        owner,_,policy,_,_=self.preparation_owner()
        owner.activation=Mock(return_value=dict(policy))
        self.assertFalse(hasattr(owner,'strategy_health'))
        self.assertTrue(owner.entry_authority_current(policy,False))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest execution_layer_v4/tests/test_successor_entry_safety_independent_v2.py::StrategyHealthGateTests -v`
Expected: `test_quarantined_strategy_health_blocks_natural_entry_authority` FAILS
(currently `entry_authority_current` has no notion of `strategy_health`, so
it returns `True` regardless). The other three tests in this class may
already pass by coincidence — that's fine, only the first one is the driving
failure.

- [ ] **Step 3: Write the minimal implementation**

In `execution_layer_v4/successor_demo_consumer_v2.py`, add the import
(extending the line added in Task 2):

```python
from .src.successor_risk_sizing_v1 import compute_capped_notional
from .src.successor_strategy_health_gate_v1 import strategy_health_state
```

In `__init__`, right after line 162
(`self.handoff_state='PUBLISHED_OUTBOX_NOT_YET_READ' if self.outbox_seen else 'WAITING_FIRST_PUBLISHED_PLAN'`),
add:

```python
        self.strategy_health={'state':'NORMAL','reasons':[]}
```

Change `entry_authority_current` (currently lines 373-379) from:

```python
    def entry_authority_current(self, policy, synthetic_test):
        # Controlled probe's temporary capability is not natural activation.
        # Natural entries require unchanged live policy immediately before writes.
        if synthetic_test:
            return policy.get('mode')=='CONTROLLED_DEMO_TEST' and policy.get('orders_enabled') is True
        current=self.activation()
        return current==policy and current.get('mode')=='ACTIVE_DEMO' and current.get('orders_enabled') is True
```

to:

```python
    def entry_authority_current(self, policy, synthetic_test):
        # Controlled probe's temporary capability is not natural activation.
        # Natural entries require unchanged live policy immediately before writes.
        if synthetic_test:
            return policy.get('mode')=='CONTROLLED_DEMO_TEST' and policy.get('orders_enabled') is True
        current=self.activation()
        return (current==policy and current.get('mode')=='ACTIVE_DEMO' and current.get('orders_enabled') is True
            and getattr(self,'strategy_health',{}).get('state')!='QUARANTINED')
```

In `cycle()`, change the block currently at lines 492-494 from:

```python
                    policy=self.activation()
                    configured_active=policy.get('orders_enabled') is True and policy.get('mode')=='ACTIVE_DEMO'
                    pending_allowed=configured_active and not any(unsafe_reservation(r) for r in self.ledger.active())
```

to:

```python
                    policy=self.activation()
                    configured_active=policy.get('orders_enabled') is True and policy.get('mode')=='ACTIVE_DEMO'
                    self.strategy_health=strategy_health_state(self.root)
                    pending_allowed=(configured_active and not any(unsafe_reservation(r) for r in self.ledger.active())
                        and self.strategy_health.get('state')!='QUARANTINED')
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest execution_layer_v4/tests/test_successor_entry_safety_independent_v2.py -v`
Expected: ALL tests in the file PASS — every `IndependentSafetyTests`,
`RiskCeilingWiringTests` (Task 2) and `StrategyHealthGateTests` test method.

- [ ] **Step 5: Commit**

```bash
git add execution_layer_v4/successor_demo_consumer_v2.py execution_layer_v4/tests/test_successor_entry_safety_independent_v2.py
git commit -m "feat(successor): wire strategy-health circuit breaker into live admission

cycle() now refreshes self.strategy_health from the real closed-trade record
once per cycle (under the write lock, alongside the existing fresh
activation() re-read). entry_authority_current()'s natural-entry branch and
cycle()'s pending_allowed both additionally require state != QUARANTINED.
The synthetic/controlled-test path and existing open-position management are
untouched; this can only block NEW natural entries.

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_015X3FvP6esPbdAmuAt3kyYs"
```

---

## Task 5: Full local regression run

**Files:** none created/modified — verification only.

- [ ] **Step 1: Run the full execution_layer_v4 test suite**

Run: `python -m pytest execution_layer_v4/tests/ -v 2>&1 | tail -80`
(If `pytest` is not installed in this environment, enumerate and run each
`test_*.py` module individually via `python -m unittest
execution_layer_v4.tests.<module_name>`, matching the approach already used
in this project's prior sessions when `pytest` was unavailable on the live
host.)

- [ ] **Step 2: Confirm no new failures**

Expected: the same pre-existing, unrelated failures as before this plan
started (if any — e.g. UI-import tests requiring `flask` in a bare
interpreter), and zero NEW failures among any test file touched by Tasks
1-4. If any touched-file test fails, stop and fix before proceeding — do
not carry a known failure into deployment.

- [ ] **Step 3: Record the baseline in the plan's tracking (no commit needed)**

Note the exact pass/fail/skip counts in your task-completion message so the
next task (deployment) has a clean before/after comparison.

---

## Task 6: Deploy to the live TrueNAS host

**Files:** (live host, via the project's existing single-deploy-path
convention — local edit already done in Tasks 1-4; this task copies it live)
- `/mnt/SlotEng/Project/trading/execution_layer_v4/src/successor_risk_sizing_v1.py` (new)
- `/mnt/SlotEng/Project/trading/execution_layer_v4/src/successor_strategy_health_gate_v1.py` (new)
- `/mnt/SlotEng/Project/trading/execution_layer_v4/successor_demo_consumer_v2.py` (modified)
- `/mnt/SlotEng/Project/trading/execution_layer_v4/config/successor_demo_activation_v2.json` (modified)
- `/mnt/SlotEng/Project/trading/execution_layer_v4/tests/test_successor_risk_sizing_v1.py` (new)
- `/mnt/SlotEng/Project/trading/execution_layer_v4/tests/test_successor_strategy_health_gate_v1.py` (new)
- `/mnt/SlotEng/Project/trading/execution_layer_v4/tests/test_successor_entry_safety_independent_v2.py` (modified)

- [ ] **Step 1: Snapshot the live files before touching them**

```bash
ssh Selcuk@192.168.100.197 '
cd /mnt/SlotEng/Project/trading
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p backups/successor_risk_stabilization_${STAMP}
cp execution_layer_v4/successor_demo_consumer_v2.py backups/successor_risk_stabilization_${STAMP}/
cp execution_layer_v4/config/successor_demo_activation_v2.json backups/successor_risk_stabilization_${STAMP}/
echo ${STAMP}
'
```

Record the printed `STAMP` value for the rollback note in Step 6.

- [ ] **Step 2: Copy the new/changed files to the live host via /tmp**

```bash
scp execution_layer_v4/src/successor_risk_sizing_v1.py \
    execution_layer_v4/src/successor_strategy_health_gate_v1.py \
    execution_layer_v4/successor_demo_consumer_v2.py \
    execution_layer_v4/config/successor_demo_activation_v2.json \
    execution_layer_v4/tests/test_successor_risk_sizing_v1.py \
    execution_layer_v4/tests/test_successor_strategy_health_gate_v1.py \
    execution_layer_v4/tests/test_successor_entry_safety_independent_v2.py \
    Selcuk@192.168.100.197:/tmp/successor_risk_stabilization/
```
(Create `/tmp/successor_risk_stabilization/` on the host first if `scp`
reports it missing: `ssh Selcuk@192.168.100.197 'mkdir -p /tmp/successor_risk_stabilization'`.)

- [ ] **Step 3: Move into place and syntax-check on the live host**

```bash
ssh Selcuk@192.168.100.197 '
cd /mnt/SlotEng/Project/trading
cp /tmp/successor_risk_stabilization/successor_risk_sizing_v1.py execution_layer_v4/src/
cp /tmp/successor_risk_stabilization/successor_strategy_health_gate_v1.py execution_layer_v4/src/
cp /tmp/successor_risk_stabilization/successor_demo_consumer_v2.py execution_layer_v4/
cp /tmp/successor_risk_stabilization/successor_demo_activation_v2.json execution_layer_v4/config/
cp /tmp/successor_risk_stabilization/test_successor_risk_sizing_v1.py execution_layer_v4/tests/
cp /tmp/successor_risk_stabilization/test_successor_strategy_health_gate_v1.py execution_layer_v4/tests/
cp /tmp/successor_risk_stabilization/test_successor_entry_safety_independent_v2.py execution_layer_v4/tests/
python3 -m py_compile execution_layer_v4/src/successor_risk_sizing_v1.py \
    execution_layer_v4/src/successor_strategy_health_gate_v1.py \
    execution_layer_v4/successor_demo_consumer_v2.py
python3 -c "import json; json.load(open(\"execution_layer_v4/config/successor_demo_activation_v2.json\"))" && echo JSON_OK
'
```
Expected: no `py_compile` errors, `JSON_OK` printed.

- [ ] **Step 4: Run the same regression suite on the live host**

```bash
ssh Selcuk@192.168.100.197 '
cd /mnt/SlotEng/Project/trading
python3 -m unittest execution_layer_v4.tests.test_successor_risk_sizing_v1 \
    execution_layer_v4.tests.test_successor_strategy_health_gate_v1 \
    execution_layer_v4.tests.test_successor_entry_safety_independent_v2 -v
'
```
Expected: all PASS, matching Task 5's local results.

- [ ] **Step 5: Restart the consumer process so the new code takes effect**

```bash
ssh Selcuk@192.168.100.197 '
cd /mnt/SlotEng/Project/trading
PID=$(cat execution_layer_v4/runtime/successor_demo_consumer_v2.json | python3 -c "import json,sys;print(json.load(sys.stdin)[\"counters\"][\"started_at_ms\"])" 2>/dev/null)
echo "pid file info (informational): $PID"
# Follow this project established restart mechanism for successor_demo_consumer_v2
# (systemd unit / supervisor / manual relaunch) — identify the exact current
# mechanism with: ps aux | grep successor_demo_consumer_v2 ; systemctl --user list-units 2>/dev/null | grep successor
'
```

Before running this step, identify the EXACT process-management mechanism
in use (systemd service, a supervisor inside `ix-trading-v4-manager-1`, or a
manually-run loop) by inspecting `ps aux | grep successor_demo_consumer_v2`
and any `systemd`/`supervisord` unit files referencing it — the handoff
document (`docs/ops/CLAUDE_HANDOFF_20261021.md`, section 2) names the raw
command (`python3 -m execution_layer_v4.successor_demo_consumer_v2 --root
/srv/ai-server/trading`) but not its supervising mechanism. Restart via
that mechanism's normal path (e.g. `systemctl restart <unit>` or the
container's own supervisor reload), not by killing the PID blind — the
singleton lock (`/tmp/successor-v4-consumer-v2.lock`) will prevent a second
instance from double-running if the old one is still exiting.

- [ ] **Step 6: Verify live evidence of the fix**

Wait for at least one `cycle()` to publish fresh status, then:

```bash
ssh Selcuk@192.168.100.197 '
cd /mnt/SlotEng/Project/trading
cat execution_layer_v4/runtime/successor_demo_consumer_v2.json | python3 -m json.tool | head -20
cat execution_layer_v4/config/successor_demo_activation_v2.json | python3 -c "import json,sys;d=json.load(sys.stdin);print(\"per_trade_risk_ceiling_usdt:\",d.get(\"per_trade_risk_ceiling_usdt\"))"
'
```
Expected: `successor_demo_consumer_v2.json`'s `generated_at_ms` is recent
(the process restarted and is running), and the activation file prints
`per_trade_risk_ceiling_usdt: 2.0`. The 3 currently open positions
(or whatever is open at deploy time) must still show unchanged
`active_reservations` entries — this deploy must not have touched them.

- [ ] **Step 7: Write the changelog entry and rollback note**

Append a new dated entry at the TOP of `CHANGELOG_AFTER_FULL_BACKUP.md`
(matching the existing "Rule-11-format" convention already used in this
project: symptom/root-cause/changed-files/backup/live-evidence/rollback),
referencing the backup stamp from Step 1 and this plan's path
(`docs/superpowers/plans/2026-10-21-successor-risk-stabilization.md`).
Rollback: restore the two modified files from
`backups/successor_risk_stabilization_<STAMP>/` and restart the consumer
process again via the same mechanism identified in Step 5; the two new
`src/` files can be left in place (they are additive and inert if unused).

- [ ] **Step 8: Commit the local plan/changelog bookkeeping**

```bash
git add CHANGELOG_AFTER_FULL_BACKUP.md
git commit -m "docs: record successor risk-stabilization Faz 1 deployment

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_015X3FvP6esPbdAmuAt3kyYs"
```
