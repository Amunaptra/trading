"""Bounded anonymous full-lifecycle collection with no retries or order calls."""
import gzip
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import collect_successor_post_reload_mark_bounds as collector


class Session:
    def __init__(self, status=200, missing=False):
        self.calls = []
        self.status = status
        self.missing = missing

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def mount(self, *args):
        pass

    def get(self, url, **kwargs):
        assert url == 'https://demo-fapi.binance.com/fapi/v1/markPriceKlines'
        assert kwargs['allow_redirects'] is False
        assert set(kwargs) == {'params', 'timeout', 'allow_redirects'}
        self.calls.append(kwargs)
        p = kwargs['params']
        data = [[at, '1', '1', '1', '1', '0', at + 59999]
                for at in range(p['startTime'], p['endTime'] + 1, 60000)]
        if self.missing:
            data.pop()
        class Response:
            status_code = self.status
            def json(self):
                return data
        return Response()


class FollowupMarkCollectionTests(unittest.TestCase):
    def fixture(self, status=200, missing=False):
        base = Path(os.environ.get('SUCCESSOR_FOLLOWUP_FIXTURES',
                                   str(Path(__file__).resolve().parents[1] / 'research_lab/reports')))
        raw = gzip.decompress((base / 'successor_matched_followup_sources_20261015_v1.json.gz').read_bytes())
        session = Session(status, missing)
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp).resolve()
            (stage / 'successor_matched_followup_sources_20261015_v1.json').write_bytes(raw)
            out = stage / 'result.json'
            with patch.object(collector, 'STAGE', stage), patch.object(collector.requests, 'Session', return_value=session), \
                 patch('sys.argv', ['collect', '--followup-lifecycle', '--output', str(out)]):
                collector.main()
            return session, json.loads(out.read_bytes())

    def test_all_sixteen_owned_minute_envelopes_no_signed_calls(self):
        session, out = self.fixture()
        self.assertEqual(len(session.calls), 16)
        self.assertEqual(out['attempted_demo_gets'], 16)
        self.assertEqual(out['signed_requests'], 0)
        self.assertEqual(out['exchange_writes'], 0)
        self.assertTrue(all(r['ok'] and r['complete_grid'] for r in out['rows']))
        for r in out['rows']:
            p = r['params']
            self.assertLessEqual(p['startTime'], r['entry_ms'])
            self.assertGreaterEqual(p['endTime'], r['exit_ms'])
            self.assertLessEqual(p['limit'], 499)

    def test_429_stops_after_one_attempt_no_retry(self):
        session, out = self.fixture(429)
        self.assertEqual(len(session.calls), 1)
        self.assertFalse(out['rows'][0]['ok'])

    def test_missing_minutes_not_interpolated_or_claimed_complete(self):
        _, out = self.fixture(missing=True)
        self.assertTrue(all(not r['ok'] and not r['complete_grid'] for r in out['rows']))


if __name__ == '__main__':
    unittest.main()
