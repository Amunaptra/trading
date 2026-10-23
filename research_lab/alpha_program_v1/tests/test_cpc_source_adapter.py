"""Receipt/source contracts only: no network or strategy replay."""
import copy
import unittest

from research_lab.alpha_program_v1.cpc_source_adapter import normalize_oi, normalize_funding

T = 900_000 * 100


def oi(event=T, receipt=T + 100, value='100', symbol='BTCUSDT'):
    return {'schema_version': 'BinanceUsdmOpenInterest5mV1', 'period': '5m',
            'source': 'binance_usdm_open_interest_statistics', 'symbol': symbol,
            'sum_open_interest': value, 'sum_open_interest_value': '10000000',
            'period_end_ms': event, 'received_at_ms': receipt,
            'source_observation_sha256': 'a' * 64}


def funding(event=T, receipt=T + 100, value='-0.0001'):
    return {'schema_version': 'CPCFundingObservationV1', 'symbol': 'BTCUSDT',
            'timestamp': event, 'received_at_ms': receipt, 'funding_rate': value,
            'source_ref': 'captured:funding:1'}


class SourceAdapterTests(unittest.TestCase):
    def test_exact_grid_preserves_oi_quantity_and_time(self):
        result = normalize_oi([oi(T-300000), oi()], decision_time=T, as_of_ms=T+100)
        self.assertEqual(len(result['rows']), 1)
        row = result['rows'][0]
        self.assertEqual((row['timestamp'], row['open_interest']), (T, 100.0))
        self.assertEqual(row['received_at_ms'], T+100)
        self.assertEqual(row['timestamp_semantics'], 'upstream_sample_boundary_unverified')

    def test_late_conflict_does_not_change_earlier_asof(self):
        records = [oi(), oi(receipt=T+200, value='200')]
        self.assertEqual(len(normalize_oi(records, decision_time=T, as_of_ms=T+100)['rows']), 1)
        later = normalize_oi(records, decision_time=T, as_of_ms=T+200)
        self.assertEqual(later['rows'], [])
        self.assertIn('conflicting_observations', str(later['diagnostics']))

    def test_equal_duplicates_earliest_receipt_and_reference(self):
        a, b, c = oi(receipt=T+150), oi(), oi(value='1e2')
        b['source_observation_sha256'] = 'b' * 64
        result = normalize_oi([a, b, c], decision_time=T, as_of_ms=T+200)
        reverse = normalize_oi([c, b, a], decision_time=T, as_of_ms=T+200)
        self.assertEqual(result['rows'], reverse['rows'])
        self.assertEqual(result['rows'][0]['source_ref'], 'a' * 64)

    def test_no_backdating_and_no_future_event(self):
        for row, reason in [(oi(receipt=T+200), 'receipt_after_as_of'),
                            (oi(event=T+900000, receipt=T+900100), 'event_after_decision')]:
            cutoff = T+100 if reason.startswith('receipt') else T+1000000
            result = normalize_oi([row], decision_time=T, as_of_ms=cutoff)
            self.assertEqual(result['rows'], [])
            self.assertIn(reason, str(result['diagnostics']))

    def test_missing_receipt_poison_key_not_zero(self):
        bad = oi()
        bad.pop('received_at_ms')
        self.assertEqual(normalize_oi([oi(), bad], decision_time=T, as_of_ms=T+100)['rows'], [])

    def test_invalid_values(self):
        for value in [True, None, 'NaN', 'Infinity', '-1', '0', '1e99999', '1e-99999']:
            with self.subTest(value=value):
                self.assertEqual(normalize_oi([oi(value=value)], decision_time=T,
                                             as_of_ms=T+100)['rows'], [])

    def test_invalid_cutoffs_and_identity(self):
        for time in [True, -1, 1.5, None]:
            self.assertEqual(normalize_oi([], decision_time=time, as_of_ms=T)['reasons'], ['invalid_cutoffs'])
        for key, value in [('period_end_ms', True), ('received_at_ms', T-1),
                           ('schema_version', 'unknown'), ('period', '15m'),
                           ('source_observation_sha256', ''), ('symbol', 'btcusdt')]:
            row = oi(); row[key] = value
            self.assertEqual(normalize_oi([row], decision_time=T, as_of_ms=T+100)['rows'], [])

    def test_funding_is_signed_and_need_not_be_on_oi_grid(self):
        for value in ['-0.001', '0', '0.001']:
            result = normalize_funding([funding(event=T-1, value=value)],
                                       decision_time=T, as_of_ms=T+100)
            self.assertEqual(result['rows'][0]['funding_rate'], float(value))
        row = funding(); row.pop('source_ref')
        self.assertEqual(normalize_funding([row], decision_time=T, as_of_ms=T+100)['rows'], [])

    def test_symbols_do_not_conflict_and_inputs_not_mutated(self):
        rows = [oi(), oi(value='200', symbol='ETHUSDT')]
        original = copy.deepcopy(rows)
        result = normalize_oi(rows, decision_time=T, as_of_ms=T+100)
        self.assertEqual(len(result['rows']), 2)
        self.assertEqual(rows, original)

    def test_rejected_keys_include_invalid_only_and_are_deterministic(self):
        rows = [oi(value=True), oi(T-900000, value='NaN'),
                oi(symbol='ETHUSDT'), oi(value='101', symbol='ETHUSDT')]
        first = normalize_oi(rows, decision_time=T, as_of_ms=T+100)
        second = normalize_oi(list(reversed(rows)), decision_time=T, as_of_ms=T+100)
        self.assertEqual(first['rejected_keys'], second['rejected_keys'])
        self.assertEqual(first['rejected_keys'], [
            {'symbol': 'BTCUSDT', 'timestamp': T-900000},
            {'symbol': 'BTCUSDT', 'timestamp': T},
            {'symbol': 'ETHUSDT', 'timestamp': T}])

    def test_late_future_and_offgrid_do_not_create_rejected_keys(self):
        rows = [oi(receipt=T+200, value=True),
                oi(event=T+900000, receipt=T+900100, value=True),
                oi(event=T-300000, receipt=None, value=True)]
        result = normalize_oi(rows, decision_time=T, as_of_ms=T+100)
        self.assertEqual(result['rejected_keys'], [])


if __name__ == '__main__':
    unittest.main()
