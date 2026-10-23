import copy
import unittest

from research_lab.alpha_program_v1.shared_public_protocol import (
    normalize_kline, normalize_funding, normalize_exchange_info, KLINES_ENDPOINT)

T = 3_600_000


def kline():
    return [0, '10', '12', '9', '11', '100', T-1, '1000', 20, '40', '400', '0']


def member(symbol='BTCUSDT', **changes):
    return dict(symbol=symbol, status='TRADING', contractType='PERPETUAL',
                quoteAsset='USDT', marginAsset='USDT', **changes)


class PublicProtocolTests(unittest.TestCase):
    def test_dated_future_does_not_poison_perpetual_universe(self):
        dated = member('BTCUSDT_260925')
        dated['contractType'] = 'CURRENT_QUARTER'
        out = normalize_exchange_info({'symbols': [dated, member()]},
                                      requested_at_ms=T, received_at_ms=T+1)
        self.assertEqual(out['symbols'], ['BTCUSDT'])

    def candle(self, row=None, **kwargs):
        args = dict(symbol='BTCUSDT', requested_at_ms=T, received_at_ms=T+100)
        args.update(kwargs)
        return normalize_kline(kline() if row is None else row, **args)

    def funding(self, row=None, **kwargs):
        args = dict(symbol='BTCUSDT', requested_at_ms=T, received_at_ms=T+100)
        args.update(kwargs)
        return normalize_funding({'symbol': 'BTCUSDT', 'fundingTime': T,
                                  'fundingRate': '0'} if row is None else row, **args)

    def test_closed_bar_header_and_durable_numbers(self):
        raw = kline()
        out = self.candle(raw)
        self.assertEqual(out['close_time'], T-1)
        self.assertEqual(out['quote_volume'], '1000')
        self.assertEqual(out['trade_count'], 20)
        self.assertTrue(out['closed'])
        self.assertEqual(out['endpoint'], KLINES_ENDPOINT)
        self.assertEqual(out['market_environment'], 'binance_usdm_public')
        self.assertEqual(out['received_at_ms'], T+100)
        raw[1] = '99'
        self.assertEqual(out['raw_payload'][1], '10')

    def test_malformed_candles(self):
        for index, value in [(0, True), (0, 1), (6, T), (8, True), (8, '20'),
                             (1, '0'), (2, '9'), (3, '11'), (5, '-1'),
                             (9, '101'), (10, '1001'), (1, 'NaN'),
                             (1, '1e9999'), (1, '1e-9999'), (1, False)]:
            with self.subTest(index=index, value=value):
                row = kline(); row[index] = value
                with self.assertRaises(ValueError):
                    self.candle(row)
        with self.assertRaises(ValueError):
            self.candle(kline()[:-1])

    def test_forward_time_and_invalid_headers(self):
        for args in [dict(requested_at_ms=T-1), dict(received_at_ms=T-1),
                     dict(requested_at_ms=True), dict(received_at_ms=1.5),
                     dict(symbol='btcusdt'), dict(symbol=' BTCUSDT')]:
            with self.assertRaises(ValueError):
                self.candle(**args)

    def test_zero_volume_and_signed_settlements(self):
        row = kline()
        for i in (5, 7, 9, 10):
            row[i] = '0'
        self.assertEqual(self.candle(row)['volume'], '0')
        for rate in ('0', '-0.001', '0.001'):
            row = {'symbol': 'BTCUSDT', 'fundingTime': T, 'fundingRate': rate}
            for regular in (False, True):
                if regular:
                    row['rateType'] = 'Regular'
                self.assertEqual(self.funding(row)['funding_rate'], rate)

    def test_reject_nonsettlement_and_symbol_mismatch(self):
        base = {'symbol': 'BTCUSDT', 'fundingTime': T, 'fundingRate': '0'}
        for key, value in [('symbol', 'ETHUSDT'), ('fundingTime', T+1),
                           ('fundingTime', True), ('fundingRate', True),
                           ('fundingRate', 'NaN'), ('rateType', 'Special'),
                           ('rateType', 'Predicted'), ('rateType', None)]:
            with self.assertRaises(ValueError):
                self.funding(dict(base, **{key: value}))

    def test_source_identity_is_payload_addressed_not_receipt_addressed(self):
        a = self.candle()
        self.assertEqual(a['source_ref'], self.candle(received_at_ms=T+200)['source_ref'])
        self.assertNotEqual(a['source_ref'], self.candle(symbol='ETHUSDT')['source_ref'])
        row = kline(); row[8] = 21
        self.assertNotEqual(a['source_ref'], self.candle(row)['source_ref'])
        self.assertNotEqual(a['source_ref'], self.funding()['source_ref'])

    def test_universe_filters_and_deduplicates_without_truncation(self):
        rows = [member('ETHUSDT'), member(), member(), member('STOCKUSDT', underlyingType='STOCK')]
        for field, value in [('status', 'PENDING_TRADING'), ('contractType', 'CURRENT_QUARTER'),
                             ('quoteAsset', 'USDC'), ('marginAsset', 'USDC')]:
            row = member('X'+field.upper()); row[field] = value; rows.append(row)
        payload = {'symbols': rows, 'serverTime': T}
        before = copy.deepcopy(payload)
        out = normalize_exchange_info(payload, requested_at_ms=T, received_at_ms=T+100)
        self.assertEqual(out['symbols'], ['BTCUSDT', 'ETHUSDT'])
        self.assertEqual(out['raw_payload'], before)
        self.assertEqual(out['schema_version'], 'SharedPublicUniverseV1')
        self.assertEqual(payload, before)

    def test_conflicting_duplicate_and_malformed_universe(self):
        for payload in [{}, {'symbols': [None]}, {'symbols': [member(), dict(member(), status='BREAK')]}]:
            with self.assertRaises(ValueError):
                normalize_exchange_info(payload, requested_at_ms=T, received_at_ms=T+100)


if __name__ == '__main__':
    unittest.main()
