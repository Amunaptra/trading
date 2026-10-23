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
