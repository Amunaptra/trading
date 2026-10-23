from types import SimpleNamespace
import unittest
from tools.successor_demo_probe_warmup import warm_quote


class WarmupTests(unittest.TestCase):
    def test_warms_existing_stream_without_rest_or_timestamp_rewrite(self):
        clock=[1000];calls=[];quote=dict(symbol='ETHUSDT',observed_at_ms=2900)
        def get(symbol,**options):
            calls.append(options);clock[0]+=1000
            if len(calls)<2:raise ValueError('demo_stream_fresh_post_plan_quote_unavailable')
            return quote
        gateway=SimpleNamespace(quotes=SimpleNamespace(get=get))
        self.assertIs(warm_quote(gateway,'ETHUSDT',clock=lambda:clock[0]),quote)
        self.assertEqual(calls[0]['deadline_ms'],calls[1]['deadline_ms'])
        self.assertEqual(calls[0]['max_age_ms'],2000)

    def test_timeout_stops_before_any_plan_exists(self):
        clock=[0]
        def get(*args,**options):
            clock[0]+=1000;raise ValueError('demo_stream_fresh_post_plan_quote_unavailable')
        with self.assertRaisesRegex(ValueError,'no_plan_created'):
            warm_quote(SimpleNamespace(quotes=SimpleNamespace(get=get)),'ETHUSDT',timeout_ms=1000,clock=lambda:clock[0])

    def test_scope_or_malformed_error_is_not_retried(self):
        def get(*args,**options):raise ValueError('demo_quote_scope_or_age_invalid')
        with self.assertRaisesRegex(ValueError,'scope'):
            warm_quote(SimpleNamespace(quotes=SimpleNamespace(get=get)),'ETHUSDT')


if __name__=='__main__':unittest.main()
