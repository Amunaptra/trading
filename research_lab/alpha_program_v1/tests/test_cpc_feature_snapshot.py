import copy
import unittest

import numpy as np
import pandas as pd

from research_lab.alpha_program_v1.cpc_feature_snapshot import build_snapshot, HOUR, ENV, _rank
from research_lab.validation_harness.alpha_discovery_v1.feature_panel import _winsorized_rank, build_symbol_features
from research_lab.alpha_program_v1.tests.test_cpc_derivative_features import sources


def fixture(count=50, length=2160):
    symbols = ['BTCUSDT'] + [f'S{i:03}USDT' for i in range(count-1)]
    bars = {}
    decision = (length+100)*HOUR-1
    for index, symbol in enumerate(symbols):
        rows = []
        for i in range(length):
            start = (100+i)*HOUR
            price = float(100 + i*.01 + np.sin(i/11+index)*.1)
            quote = 1000 + i % 51 + index
            rows.append(dict(schema_version='BinanceUsdmClosedKline1hV1', symbol=symbol, timeframe='1h', open_time=start, close_time=start+HOUR-1,
                open=price, high=price+1, low=price-1, close=price, volume=10,
                quote_volume=quote, trade_count=100+i%35, taker_buy_quote=float(quote*(.5+.1*np.sin(i))),
                closed=True, market_environment=ENV, requested_at_ms=decision+1,
                received_at_ms=decision+2, source_ref=f'{symbol}:{i}'))
        bars[symbol] = rows
    universe = dict(schema_version='SharedPublicUniverseV1', symbols=symbols,
                    received_at_ms=decision+2, source_ref='universe:fixture', market_environment=ENV)
    return bars, universe, decision


class SnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bars, cls.universe, cls.decision = fixture()

    def build(self, bars=None, universe=None):
        return build_snapshot(self.bars if bars is None else bars, [], [],
            universe=self.universe if universe is None else universe,
            decision_time=self.decision, as_of_ms=self.decision+2)

    def test_capacity_and_missing_derivative_counts(self):
        result = self.build()
        self.assertEqual(result['universe_count'], 50)
        self.assertEqual(result['feature_counts']['multi_horizon_momentum'], 50)
        self.assertEqual(result['feature_counts']['oi_change_6h_z30'], 0)
        universe = dict(self.universe, symbols=self.universe['symbols'][:-1])
        result = self.build(universe=universe)
        self.assertEqual(result['universe_count'], 49)
        self.assertIsNone(result['rows'][0]['multi_horizon_momentum_rank'])

    def test_parity_frozen_candle_features_and_ranks(self):
        row = self.build()['rows'][0]
        bars = pd.DataFrame(self.bars['BTCUSDT'])
        expected = build_symbol_features('BTCUSDT', '1h', bars, bars, pd.DataFrame(), pd.DataFrame(), 0).iloc[-1]
        for name in ('return_4', 'return_12', 'return_24', 'atr14', 'quote_volume_z48',
                     'trade_count_z48', 'taker_imbalance', 'taker_imbalance_change'):
            self.assertAlmostEqual(row[name], expected[name], places=12)
        values = pd.Series([float(i % 17) for i in range(53)] + [np.nan])
        pd.testing.assert_series_equal(_rank(values), _winsorized_rank(values))

    def test_additive_entry_state_features_are_causal_and_defined(self):
        row = self.build()['rows'][0]
        for name in ('rsi14', 'ema20', 'ema20_atr_extension',
                     'pre_decision_atr14', 'decision_candle_open',
                     'decision_candle_high', 'decision_candle_low',
                     'momentum_acceleration_1h_vs_prior3', 'trend_age_up',
                     'trend_age_down', 'decision_candle_close_location'):
            self.assertIn(name, row)
            self.assertIsNotNone(row[name])
        self.assertGreaterEqual(row['rsi14'], 0)
        self.assertLessEqual(row['rsi14'], 100)
        self.assertGreaterEqual(row['decision_candle_close_location'], 0)
        self.assertLessEqual(row['decision_candle_close_location'], 1)

    def test_fixed_core_liquidity_contract_is_materialized_point_in_time(self):
        rows = self.build()['rows']
        by_symbol = {row['symbol']: row for row in rows}
        least_liquid = by_symbol['BTCUSDT']
        self.assertTrue(least_liquid['liquidity_history_continuous_30d'])
        self.assertEqual(least_liquid['liquidity_coverage_7d'], 1.0)
        self.assertLess(least_liquid['liquidity_median_daily_quote_30d'], 10_000_000)
        self.assertFalse(least_liquid['liquidity_eligible'])
        self.assertGreater(least_liquid['liquidity_rank_30d'], .75)
        self.assertFalse(by_symbol['S048USDT']['liquidity_eligible'])
        self.assertLessEqual(by_symbol['S048USDT']['liquidity_rank_30d'], .75)

    def test_receipt_filter_conflict_and_order(self):
        bars = dict(self.bars)
        rows = list(bars['BTCUSDT'])
        rows.append(dict(rows[-1], close=rows[-1]['close']+.1, received_at_ms=self.decision+3))
        bars['BTCUSDT'] = rows
        expected = self.build()
        self.assertEqual(self.build(bars)['snapshot_id'], expected['snapshot_id'])
        bars = {key: list(reversed(value)) for key, value in reversed(list(bars.items()))}
        self.assertEqual(self.build(bars)['snapshot_id'], expected['snapshot_id'])
        bars['BTCUSDT'].append(dict(self.bars['BTCUSDT'][-1], close=self.bars['BTCUSDT'][-1]['close']+.1))
        result = self.build(bars)
        self.assertNotEqual(result['snapshot_id'], expected['snapshot_id'])
        self.assertFalse(result['rows'][0]['btc_exact_bar'])

    def test_same_ohlc_monotonic_settlement_revision_is_not_a_conflict(self):
        bars = {key: list(value) for key, value in self.bars.items()}
        original = dict(bars['BTCUSDT'][-1], requested_at_ms=self.decision+1,
                        received_at_ms=self.decision+1)
        bars['BTCUSDT'][-1] = original
        revision = dict(
            original,
            volume=str(float(original['volume']) + 1),
            quote_volume=str(float(original['quote_volume']) + 10),
            trade_count=int(original['trade_count']) + 1,
            taker_buy_quote=str(float(original['taker_buy_quote']) + 5),
            received_at_ms=self.decision + 2,
            requested_at_ms=self.decision + 2,
            source_ref='official-rest-settlement-revision',
        )
        bars['BTCUSDT'].append(revision)
        result = self.build(bars)
        self.assertTrue(result['rows'][0]['btc_exact_bar'])
        self.assertEqual(result['feature_counts']['relative_btc_12'], 50)

    def test_monotonic_close_and_range_settlement_revision_is_not_a_conflict(self):
        bars = {key: list(value) for key, value in self.bars.items()}
        original = dict(bars['BTCUSDT'][-1], requested_at_ms=self.decision+1,
                        received_at_ms=self.decision+1)
        bars['BTCUSDT'][-1] = original
        revision = dict(
            original,
            high=str(float(original['high']) + .2),
            low=str(float(original['low']) - .2),
            close=str(float(original['close']) + .1),
            volume=str(float(original['volume']) + 1),
            quote_volume=str(float(original['quote_volume']) + 10),
            trade_count=int(original['trade_count']) + 1,
            taker_buy_quote=str(float(original['taker_buy_quote']) + 5),
            received_at_ms=self.decision + 2,
            requested_at_ms=self.decision + 2,
            source_ref='official-rest-price-settlement-revision',
        )
        bars['BTCUSDT'].append(revision)
        result = self.build(bars)
        self.assertTrue(result['rows'][0]['btc_exact_bar'])
        self.assertEqual(result['feature_counts']['relative_btc_12'], 50)

    def test_settlement_revision_cannot_change_open_or_contract_range(self):
        for field, delta in (('open', .1), ('high', -.2), ('low', .2)):
            with self.subTest(field=field):
                bars = {key: list(value) for key, value in self.bars.items()}
                original = dict(bars['BTCUSDT'][-1], requested_at_ms=self.decision+1,
                                received_at_ms=self.decision+1)
                bars['BTCUSDT'][-1] = original
                changed = {field: float(original[field]) + delta}
                revision = dict(
                    original,
                    **changed,
                    volume=str(float(original['volume']) + 1),
                    quote_volume=str(float(original['quote_volume']) + 10),
                    trade_count=int(original['trade_count']) + 1,
                    taker_buy_quote=str(float(original['taker_buy_quote']) + 5),
                    received_at_ms=self.decision + 2,
                    requested_at_ms=self.decision + 2,
                    source_ref='invalid-price-settlement-revision',
                )
                bars['BTCUSDT'].append(revision)
                self.assertFalse(self.build(bars)['rows'][0]['btc_exact_bar'])

    def test_same_ohlc_cumulative_regression_remains_poisoned(self):
        bars = {key: list(value) for key, value in self.bars.items()}
        original = dict(bars['BTCUSDT'][-1], requested_at_ms=self.decision+1,
                        received_at_ms=self.decision+1)
        bars['BTCUSDT'][-1] = original
        revision = dict(
            original,
            volume=str(float(original['volume']) - .1),
            received_at_ms=self.decision + 2,
            requested_at_ms=self.decision + 2,
            source_ref='regressive-revision',
        )
        bars['BTCUSDT'].append(revision)
        self.assertFalse(self.build(bars)['rows'][0]['btc_exact_bar'])

    def test_official_rest_stable_envelope_correction_may_reduce_cumulative_fields(self):
        bars = {key: list(value) for key, value in self.bars.items()}
        endpoint = 'https://fapi.binance.com/fapi/v1/klines'
        original = dict(
            bars['BTCUSDT'][-1], requested_at_ms=self.decision+1,
            received_at_ms=self.decision+1, endpoint=endpoint, source=endpoint)
        bars['BTCUSDT'][-1] = original
        revision = dict(
            original,
            close=str(float(original['close']) + .1),
            volume=str(float(original['volume']) - .1),
            quote_volume=str(float(original['quote_volume']) - 1),
            trade_count=int(original['trade_count']) - 1,
            taker_buy_quote=str(float(original['taker_buy_quote']) - .5),
            received_at_ms=self.decision + 2,
            requested_at_ms=self.decision + 2,
            source_ref='official-rest-final-correction',
        )
        bars['BTCUSDT'].append(revision)

        result = self.build(bars)

        self.assertTrue(result['rows'][0]['btc_exact_bar'])
        self.assertEqual(result['feature_counts']['relative_btc_12'], 50)

    def test_membership_does_not_require_old_continuity(self):
        bars = dict(self.bars)
        rows = list(bars['BTCUSDT'])
        rows[0] = dict(rows[0], open_time=rows[0]['open_time']-HOUR, close_time=rows[0]['close_time']-HOUR)
        bars['BTCUSDT'] = rows
        result = self.build(bars)
        self.assertEqual(result['universe_count'], 50)
        self.assertTrue(result['rows'][0]['regular_49'])

    def test_future_universe_and_snapshot_provenance(self):
        with self.assertRaises(ValueError):
            self.build(universe=dict(self.universe, received_at_ms=self.decision+3))
        expected = self.build()
        changed = self.build(universe=dict(self.universe, source_ref='new-universe'))
        self.assertNotEqual(changed['snapshot_id'], expected['snapshot_id'])
        bars = dict(self.bars)
        rows = list(bars['S001USDT'])
        rows[0] = dict(rows[0], source_ref='different-membership-source')
        bars['S001USDT'] = rows
        self.assertNotEqual(self.build(bars)['snapshot_id'], expected['snapshot_id'])

    def test_missing_one_funding_does_not_reduce_oi_rank_counts(self):
        original_oi, original_funding, event = sources()
        shift = (self.decision // HOUR)*HOUR - event
        oi, funding = [], []
        for symbol in self.universe['symbols']:
            oi.extend(dict(row, symbol=symbol, period_end_ms=row['period_end_ms']+shift,
                           received_at_ms=self.decision+2, market_environment=ENV) for row in original_oi)
            if symbol != 'BTCUSDT':
                funding.extend(dict(row, symbol=symbol, timestamp=row['timestamp']+shift,
                                    received_at_ms=self.decision+2, market_environment=ENV) for row in original_funding)
        result = build_snapshot(self.bars, oi, funding, universe=self.universe,
                                decision_time=self.decision, as_of_ms=self.decision+2)
        self.assertEqual(result['feature_counts']['oi_change_6h_z30'], 50)
        self.assertEqual(result['universe_count'], 50)
        self.assertIsNone(result['rows'][0]['funding_z30'])


if __name__ == '__main__':
    unittest.main()
