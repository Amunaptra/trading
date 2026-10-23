import importlib.util
from pathlib import Path
import unittest
from research_lab.cpc_successor_v1.bar_volume_v3 import normalize_volume,volume_evidence
from research_lab.cpc_successor_v1.tests.test_five_minute_source_v2 import receipt
from research_lab.cpc_successor_v1.tests import test_public_5m_feed_v2 as legacy


ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('research_lab.cpc_successor_v1.public_5m_feed_volume_candidate',
    ROOT/'tmp/successor_volume_contract/public_5m_feed_v2.py')
feed=importlib.util.module_from_spec(spec);spec.loader.exec_module(feed)


class BarVolumeTests(unittest.TestCase):
    def test_ws_volume_preserved_and_ohlc_contract_unchanged(self):
        payload=legacy.PublicFeedTests().ws(v='123.5')
        row=feed.closed_ws_receipt(payload,symbol='AAAUSDT',received_at_ms=300150)
        self.assertEqual(123.5,row['volume']);self.assertEqual('OK',row['volume_quality'])
        self.assertEqual(101,float(row['close']))

    def test_rest_volume_clock_preserved(self):
        rows=feed.bootstrap_receipts([[0,'100','102','99','101','10',299999]],
            symbol='AAAUSDT',requested_at_ms=300010,received_at_ms=300150)
        self.assertEqual(10,rows[0]['volume']);self.assertEqual(300150,rows[0]['received_at_ms'])

    def test_missing_invalid_and_zero_are_distinct(self):
        self.assertEqual('MISSING',normalize_volume(None)['volume_quality'])
        self.assertEqual('NO_RECORDED_TRADES',normalize_volume('0')['volume_quality'])
        for raw in (-1,float('nan'),True,'broken',10**1000):
            self.assertEqual('INVALID',normalize_volume(raw)['volume_quality'])

    def test_old_archive_is_missing_not_neutral_zero(self):
        data=volume_evidence([receipt()],symbol='AAAUSDT',as_of_ms=300150,max_close_delay_ms=1000)
        self.assertIsNone(data['bars'][0]['volume']);self.assertFalse(data['eligible_for_execution'])

    def test_duplicate_volume_conflict_not_silently_selected(self):
        first=dict(receipt(),volume=10);second=dict(first,volume=12,received_at_ms=300120)
        data=volume_evidence([first,second],symbol='AAAUSDT',as_of_ms=300150,max_close_delay_ms=1000)
        self.assertEqual('CONFLICT',data['bars'][0]['volume_quality'])


def load_tests(loader,standard,pattern):
    class CandidateLegacyAdapterTests(legacy.PublicFeedTests):
        def setUp(self):
            self.saved=(legacy.bootstrap_receipts,legacy.closed_ws_receipt,legacy.public_stream_url)
            legacy.bootstrap_receipts=feed.bootstrap_receipts
            legacy.closed_ws_receipt=feed.closed_ws_receipt
            legacy.public_stream_url=feed.public_stream_url
        def tearDown(self):
            legacy.bootstrap_receipts,legacy.closed_ws_receipt,legacy.public_stream_url=self.saved
    standard.addTests(loader.loadTestsFromTestCase(CandidateLegacyAdapterTests))
    return standard


if __name__=='__main__':unittest.main()
