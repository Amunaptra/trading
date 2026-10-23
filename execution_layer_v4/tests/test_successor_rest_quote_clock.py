"""REST must use exchange transaction time, never HTTP freshness as price age."""
import unittest
from contextlib import nullcontext
from unittest.mock import Mock, patch

from execution_layer_v4 import successor_demo_gateway_v2 as gateway


class RestQuoteClockTests(unittest.TestCase):
    def gateway(self, transaction=11200):
        value = gateway.DemoGateway.__new__(gateway.DemoGateway)
        payload = dict(symbol='BTCUSDT', bidPrice='99', askPrice='100', time=transaction)
        value.client = Mock()
        value.client.demo_get.return_value = dict(ok=True, read_started_at_ms=11300, data=payload)
        return value

    def test_fresh_http_cannot_refresh_old_exchange_book(self):
        value = self.gateway(9000)
        with patch.object(gateway, 'milliseconds', return_value=11400):
            with self.assertRaises(ValueError):
                value.market('BTCUSDT', not_before_ms=8000, max_age_ms=2000)

    def test_exchange_quote_before_plan_rejected_even_with_post_plan_http(self):
        value = self.gateway(10800)
        with patch.object(gateway, 'milliseconds', return_value=11400):
            with self.assertRaises(ValueError):
                value.market('BTCUSDT', not_before_ms=10900)

    def test_fresh_exchange_and_http_clocks_preserved_separately(self):
        value = self.gateway()
        with patch.object(gateway, 'milliseconds', return_value=11400):
            quote = value.market('BTCUSDT', not_before_ms=10900)
        self.assertEqual(quote['observed_at_ms'], 11200)
        self.assertEqual(quote['exchange_event_at_ms'], 11200)
        self.assertEqual(quote['received_at_ms'], 11400)
        self.assertEqual(quote['read_started_at_ms'], 11300)

    def test_missing_boolean_and_future_transaction_not_replaced_by_http(self):
        for stamp in (None, True, 11401):
            with self.subTest(stamp=stamp):
                value = self.gateway(stamp)
                with patch.object(gateway, 'milliseconds', return_value=11400):
                    with self.assertRaises(ValueError):
                        value.market('BTCUSDT')

    def test_existing_custom_quote_age_limit_applies_to_exchange_time(self):
        value = self.gateway(10399)
        with patch.object(gateway, 'milliseconds', return_value=11400):
            with self.assertRaises(ValueError):
                value.market('BTCUSDT', max_age_ms=1000)

    def test_exact_age_boundary_and_exchange_post_plan_quote_allowed(self):
        value = self.gateway(9400)
        with patch.object(gateway, 'milliseconds', return_value=11400):
            quote = value.market('BTCUSDT', not_before_ms=9400, max_age_ms=2000)
        self.assertEqual(quote['observed_at_ms'], 9400)

    def test_ws_recovery_cannot_accept_stale_book_via_new_http(self):
        value=self.gateway(9000)
        value.quotes=Mock()
        value.quotes.get.side_effect=ValueError('demo_stream_fresh_post_plan_quote_unavailable')
        value.client.read_deadline=lambda _:nullcontext()
        with patch.object(gateway,'milliseconds',return_value=11400):
            with self.assertRaisesRegex(ValueError,'stale_event_timestamp'):
                value.market('BTCUSDT',not_before_ms=8000,deadline_ms=16000)
        self.assertEqual(value.client.demo_get.call_count,1)

    def test_ws_recovery_uses_original_exchange_time_without_extra_request(self):
        value=self.gateway(11200)
        value.quotes=Mock()
        value.quotes.get.side_effect=ValueError('demo_stream_fresh_post_plan_quote_unavailable')
        value.client.read_deadline=lambda _:nullcontext()
        with patch.object(gateway,'milliseconds',return_value=11400):
            quote=value.market('BTCUSDT',not_before_ms=10900,deadline_ms=16000)
        self.assertEqual(quote['observed_at_ms'],11200)
        self.assertEqual(quote['quote_transport'],'DEMO_REST_FRESH_RECOVERY')
        self.assertEqual(value.client.demo_get.call_count,1)

    def test_retrieval_cannot_extend_original_deadline(self):
        value=self.gateway(11200)
        with patch.object(gateway,'milliseconds',return_value=11400):
            with self.assertRaisesRegex(ValueError,'not_fresh'):
                value.market('BTCUSDT',deadline_ms=11400)


if __name__ == '__main__':
    unittest.main()
