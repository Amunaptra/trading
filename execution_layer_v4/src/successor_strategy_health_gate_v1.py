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
