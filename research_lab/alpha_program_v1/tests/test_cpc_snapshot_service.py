from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from research_lab.alpha_program_v1.cpc_snapshot_service import (
    BoundedOIReader, CPCSnapshotService, HOUR, PUBLIC_OI_ENDPOINT,
    build_monitoring_snapshot, build_portfolio_monitoring_snapshot,
    next_tick_delay_seconds, read_portfolio_context_symbols,
)
from research_lab.alpha_program_v1.liquidation_stabilization_forward_capture import DailyHashChainWriter
from research_lab.alpha_program_v1.shared_public_protocol import normalize_funding, normalize_kline
from research_lab.alpha_program_v1.shared_public_store import SharedPublicStore

GRID = 900_000


def oi(symbol: str, event: int, receipt: int, *, value: str = '100', public=True) -> dict:
    row = {
        'schema_version': 'BinanceUsdmOpenInterest5mV1', 'runtime_authority': 'NONE',
        'source': 'binance_usdm_open_interest_statistics', 'symbol': symbol, 'period': '5m',
        'endpoint': PUBLIC_OI_ENDPOINT, 'source_ref': PUBLIC_OI_ENDPOINT,
        'sum_open_interest': value, 'sum_open_interest_value': '1000',
        'period_end_ms': event, 'requested_at_ms': receipt-1, 'received_at_ms': receipt,
        'source_observation_sha256': f'{symbol}:{event}:{value}:{receipt}', 'raw_payload': {},
    }
    if public:
        row['market_environment'] = 'binance_usdm_public'
    return row


def bar(index: int, receipt: int) -> dict:
    return normalize_kline([index*HOUR, '10', '12', '9', '11', '100',
                            (index+1)*HOUR-1, '1000', 20, '40', '400', '0'],
                           symbol='BTCUSDT', requested_at_ms=receipt-1,
                           received_at_ms=receipt)


class CPCSnapshotServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.oi_root = self.root/'data_lake/market_state/binance_usdm/open_interest_5m'
        self.state = self.root/'research_lab/runtime/cpc_oi_reader_state.json'

    def tearDown(self):
        self.temp.cleanup()

    def test_tick_cadence_aligns_to_hour_close_settle_window(self):
        self.assertEqual(26.0, next_tick_delay_seconds(HOUR - 11_000, 60.0))
        self.assertEqual(60.0, next_tick_delay_seconds(HOUR + 20_000, 60.0))
        self.assertEqual(60.0, next_tick_delay_seconds(HOUR + 15_000, 60.0))

    def test_portfolio_context_is_bounded_normalized_and_fail_closed(self):
        path = self.root / 'context.json'
        self.assertEqual([], read_portfolio_context_symbols(path))
        path.write_text(json.dumps({
            'schema_version': 'CPCPortfolioCorrelationContextV1',
            'symbols': ['ETHUSDT', 'BTCUSDT'],
        }), encoding='utf-8')
        self.assertEqual(['BTCUSDT', 'ETHUSDT'], read_portfolio_context_symbols(path))
        path.write_text(json.dumps({
            'schema_version': 'CPCPortfolioCorrelationContextV1',
            'symbols': ['btcusdt'],
        }), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'portfolio_context_invalid'):
            read_portfolio_context_symbols(path)

    def test_monitoring_projection_is_bounded_and_excludes_heavy_rows(self):
        snapshot = {
            'snapshot_id': 'snapshot-1', 'as_of_ms': 1234, 'universe_count': 20,
            'feature_counts': {'momentum_rank': 20},
            'rows': [{'symbol': f'S{i}USDT', 'raw': 'never surfaced'} for i in range(20)],
        }
        decision = {
            'status': 'NO_CANDIDATE', 'decision_time': 999,
            'reasons': ['no_eligible_symbol'], 'accepted_selection_state': 'NOT_BOUND',
            'candidate': None,
            'diagnostics': [
                {
                    'symbol': f'S{i}USDT', 'status': 'INELIGIBLE',
                    'reasons': ['momentum_threshold'] + (['oi_rank_threshold'] if i % 2 else []),
                    'metrics': {'selector_score': i / 20, 'momentum_rank': i / 20,
                                'unknown_heavy_metric': 'never surfaced'},
                }
                for i in range(20)
            ],
        }
        payload = build_monitoring_snapshot(snapshot, decision)
        self.assertTrue(payload['read_only'])
        self.assertEqual('NONE', payload['runtime_authority'])
        self.assertEqual(20, payload['diagnostics_count'])
        self.assertEqual(12, len(payload['least_blocked']))
        self.assertEqual(20, payload['rejection_reason_counts'][0]['count'])
        self.assertNotIn('rows', payload)
        self.assertNotIn('diagnostics', payload)
        self.assertNotIn('unknown_heavy_metric', payload['least_blocked'][0]['metrics'])

    def test_portfolio_monitoring_projection_is_bounded(self):
        pool = {'snapshot_id': 'snapshot-1', 'decision_time': 999,
                'status': 'CANDIDATE_POOL', 'counts': {'pooled': 30},
                'candidates': [
                    {'candidate_id': f'id-{index}', 'pool_rank': index + 1,
                     'symbol': f'S{index}USDT', 'side': 'long',
                     'selector_score': 1-index/100, 'heavy': 'excluded'}
                    for index in range(30)]}
        correlations = {'evidence_id': 'corr-1', 'lookback_hours': 720,
                        'pairs': {'A|B': 0.2},
                        'unavailable_pairs': {'A|C': 'missing'}}
        payload = build_portfolio_monitoring_snapshot(pool, correlations)
        self.assertEqual(20, len(payload['candidates']))
        self.assertTrue(payload['candidate_list_truncated'])
        self.assertNotIn('heavy', payload['candidates'][0])
        self.assertEqual(1, payload['correlation_unavailable_pair_count'])

    def test_oi_reader_incremental_restart_bounds_conflicts_rejections_and_future(self):
        writer = DailyHashChainWriter(self.oi_root, 'observations.jsonl')
        missing = 20*GRID
        for index in range(61):
            if index != 20:  # an actual source gap remains a gap
                writer.append(oi('BTCUSDT', index*GRID, 100*HOUR+index), 100*HOUR+index)
        # Same identifiable key conflict and an unverified legacy/public-env row
        # are retained for downstream rejected_keys rather than latest-wins.
        writer.append(oi('BTCUSDT', 60*GRID, 100*HOUR+100, value='101'), 100*HOUR+100)
        writer.append(oi('ETHUSDT', 60*GRID, 100*HOUR+101, public=False), 100*HOUR+101)
        writer.append(oi('BTCUSDT', 500*GRID, 100*HOUR+102), 100*HOUR+102)
        reader = BoundedOIReader(self.oi_root, self.state)
        rows, changed, status = reader.update(anchor_ms=61*GRID)
        self.assertTrue(changed)
        btc_past = [r for r in rows if r['symbol'] == 'BTCUSDT' and r['period_end_ms'] <= 61*GRID]
        self.assertLessEqual(len({r['period_end_ms'] for r in btc_past}), 55)
        self.assertNotIn(missing, {r['period_end_ms'] for r in btc_past})
        self.assertEqual(2, sum(r['period_end_ms'] == 60*GRID for r in btc_past))
        rejected = next(r for r in rows if r['symbol'] == 'ETHUSDT')
        self.assertEqual('UNVERIFIED_LEGACY_SOURCE_ENVIRONMENT', rejected['schema_version'])
        self.assertEqual(1, sum(r['period_end_ms'] > 61*GRID for r in rows))
        seen = status['source_records_seen']

        writer.append(oi('BTCUSDT', 61*GRID, 101*HOUR), 101*HOUR)
        resumed = BoundedOIReader(self.oi_root, self.state)
        rows2, changed2, status2 = resumed.update(anchor_ms=61*GRID)
        self.assertTrue(changed2)
        self.assertEqual(seen+1, status2['source_records_seen'])
        self.assertIn(61*GRID, {r['period_end_ms'] for r in rows2})
        _, changed3, _ = resumed.update(anchor_ms=61*GRID)
        self.assertFalse(changed3)

    def test_legacy_requires_explicit_exact_verified_adaptation(self):
        writer = DailyHashChainWriter(self.oi_root, 'observations.jsonl')
        writer.append(oi('BTCUSDT', GRID, 2*GRID, public=False), 2*GRID)
        strict = BoundedOIReader(self.oi_root, self.state)
        rows, _, _ = strict.update(anchor_ms=3*GRID)
        self.assertEqual('UNVERIFIED_LEGACY_SOURCE_ENVIRONMENT', rows[0]['schema_version'])
        self.state.unlink()
        mapped = BoundedOIReader(self.oi_root, self.state,
                                 legacy_public_endpoint=PUBLIC_OI_ENDPOINT)
        rows, _, _ = mapped.update(anchor_ms=3*GRID)
        self.assertEqual('binance_usdm_public', rows[0]['market_environment'])
        self.assertIn('legacy_environment_adaptation', rows[0])

    def test_oi_reader_verifies_unicode_symbols_with_writer_canonicalization(self):
        """Writer hashes UTF-8 bytes; reader must not ASCII-escape them."""
        writer = DailyHashChainWriter(self.oi_root, 'observations.jsonl')
        writer.append(oi('哈基米USDT', GRID, 2*GRID), 2*GRID)
        rows, changed, status = BoundedOIReader(self.oi_root, self.state).update(
            anchor_ms=3*GRID)
        self.assertTrue(changed)
        self.assertEqual(rows[0]['symbol'], '哈基米USDT')
        self.assertEqual(status['source_records_seen'], 1)

    def test_far_behind_reader_prunes_during_catchup(self):
        writer = DailyHashChainWriter(self.oi_root, 'observations.jsonl')
        # Lower the module high-water mark so the fixture proves that repeated
        # mid-stream pruning preserves the latest exact-grid keys and chain.
        for index in range(140):
            writer.append(oi('BTCUSDT', index*GRID, 200*HOUR+index), 200*HOUR+index)
        with patch('research_lab.alpha_program_v1.cpc_snapshot_service.OI_PRUNE_HIGH_WATER_ROWS', 60):
            rows, changed, status = BoundedOIReader(self.oi_root, self.state).update(
                anchor_ms=140*GRID)
        self.assertTrue(changed)
        self.assertEqual(status['source_records_seen'], 140)
        self.assertLessEqual(len(rows), 55)
        self.assertEqual(max(row['period_end_ms'] for row in rows), 139*GRID)

    def test_service_exact_close_cutoffs_readonly_provenance_and_debounce(self):
        cutoff = 100*HOUR + 1234
        universe = {'schema_version': 'SharedPublicUniverseV1',
                    'market_environment': 'binance_usdm_public',
                    'received_at_ms': cutoff-1, 'source_ref': 'exchange-info:test',
                    'symbols': ['BTCUSDT']}
        funding = normalize_funding({'symbol': 'BTCUSDT', 'fundingTime': 90*HOUR,
                                     'fundingRate': '0'}, symbol='BTCUSDT',
                                    requested_at_ms=cutoff-2, received_at_ms=cutoff-1)
        with SharedPublicStore(self.root) as writer:
            writer.state_set('public_universe', universe)
            writer.append('klines', 'BTCUSDT', [bar(99, cutoff-1)])
            writer.append('funding', 'BTCUSDT', [funding])
        service = CPCSnapshotService(self.root)
        captured = []

        def fake_build(bars, oi_rows, funding_rows, **kwargs):
            # Mapping stays lazy and is usable inside the held transaction.
            self.assertFalse(isinstance(bars, dict))
            self.assertEqual(cutoff, kwargs['as_of_ms'])
            self.assertEqual(100*HOUR-1, kwargs['decision_time'])
            self.assertEqual('exchange-info:test', kwargs['universe']['source_ref'])
            self.assertEqual(100*HOUR-1, bars.get('BTCUSDT')[-1]['close_time'])
            self.assertEqual('BTCUSDT', funding_rows[0]['symbol'])
            captured.append(1)
            return {'snapshot_id': f'snapshot-{len(captured)}', 'as_of_ms': cutoff,
                    'universe_count': 1, 'feature_counts': {}, 'rows': []}

        try:
            with patch('research_lab.alpha_program_v1.cpc_snapshot_service.build_snapshot', fake_build):
                self.assertTrue(service.tick(as_of_ms=cutoff))
                self.assertTrue(service.tick(as_of_ms=cutoff))
                self.assertEqual(1, len(captured))
                service.portfolio_context_path.parent.mkdir(parents=True, exist_ok=True)
                service.portfolio_context_path.write_text(json.dumps({
                    'schema_version': 'CPCPortfolioCorrelationContextV1',
                    'symbols': ['BTCUSDT'],
                }), encoding='utf-8')
                self.assertTrue(service.tick(as_of_ms=cutoff))
                self.assertEqual(2, len(captured))
                # A later bootstrap/cache commit at the same decision close must
                # invalidate UNAVAILABLE output instead of freezing it forever.
                with SharedPublicStore(self.root) as writer:
                    writer.state_set('bootstrap_progress', {'complete': True})
                self.assertTrue(service.tick(as_of_ms=cutoff))
                self.assertEqual(3, len(captured))
            decision = json.loads(service.decision_path.read_text())
            monitoring = json.loads(service.monitoring_path.read_text())
            self.assertEqual('NONE', decision['runtime_authority'])
            self.assertEqual('NONE', decision['execution_authority'])
            self.assertIsNone(decision['intent'])
            self.assertIsNone(decision['order'])
            self.assertEqual('NOT_BOUND', decision['accepted_selection_state'])
            self.assertEqual('CPCMonitoringSnapshotV1', monitoring['schema_version'])
            self.assertNotIn('rows', monitoring)
            self.assertEqual(service.monitoring_path.as_posix(),
                             service.status_payload()['outputs']['monitoring'])
            self.assertTrue(service.portfolio_pool_path.exists())
            self.assertTrue(service.portfolio_correlation_path.exists())
            self.assertTrue(service.portfolio_monitoring_path.exists())
            correlations = json.loads(service.portfolio_correlation_path.read_text())
            self.assertEqual(['BTCUSDT'], correlations['context_symbols'])
        finally:
            service.close()


if __name__ == '__main__':
    unittest.main()
