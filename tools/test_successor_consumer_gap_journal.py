import copy
import unittest
from tools.audit_successor_consumer_gap_journal import analyze,join_price_diagnostic


class GapTests(unittest.TestCase):
    def fixture(self):
        source=dict(rows=[dict(candidate='c',symbol='XUSDT',side='long',public_pass=True,
            owner_quality='NO_DURABLE_RESERVATION_OBSERVED',evidence=[dict(event=dict(
                kind='SIGNAL_PLAN_PUBLICATION',published_at_ms=1000))])])
        attempt=dict(candidate='c',finished=1100,payload=dict(candidate_id='c',symbol='XUSDT',
            finished_at_ms=1100,original_expires_at_ms=1500,plan_hash='h',
            status='DEMO_COST_OUTSIDE_ORIGINAL_SOURCE_POLICY'))
        return source,dict(attempts=[attempt],owners=[])

    def test_status_is_not_replaced_with_invented_reason(self):
        source,snapshot=self.fixture();r=analyze(source,snapshot)['rows'][0]
        self.assertEqual(r['recorded_status'],'DEMO_COST_OUTSIDE_ORIGINAL_SOURCE_POLICY')
        self.assertEqual(r['historical_reason'],'NO_REASON_FIELD')
        self.assertFalse(r['full_archived_plan_hash_independently_verified'])

    def test_absence_is_unknown_not_disabled_or_expired(self):
        source,snapshot=self.fixture();snapshot['attempts']=[]
        r=analyze(source,snapshot)['rows'][0]
        self.assertEqual(r['historical_reason'],'UNKNOWN')
        self.assertTrue(r['absence_not_proof_of_no_consumer_read'])

    def test_wrong_symbol_rejected(self):
        source,snapshot=self.fixture();snapshot['attempts'][0]['payload']['symbol']='YUSDT'
        with self.assertRaises(ValueError):analyze(source,snapshot)

    def test_attempt_before_publication_rejected(self):
        source,snapshot=self.fixture();snapshot['attempts'][0]['finished']=999
        snapshot['attempts'][0]['payload']['finished_at_ms']=999
        with self.assertRaises(ValueError):analyze(source,snapshot)

    def test_duplicate_snapshot_rejected(self):
        source,snapshot=self.fixture();snapshot['attempts']*=2
        with self.assertRaises(ValueError):analyze(source,snapshot)

    def test_owner_plan_mismatch_rejected(self):
        source,snapshot=self.fixture();snapshot['owners']=[dict(candidate='c',state='CLOSED',plan_hash='other')]
        with self.assertRaises(ValueError):analyze(source,snapshot)

    def test_late_completion_is_reported_not_silently_discarded(self):
        source,snapshot=self.fixture();snapshot['attempts'][0]['payload']['original_expires_at_ms']=1050
        self.assertFalse(analyze(source,snapshot)['rows'][0]['finished_before_original_expiry'])

    def test_future_path_does_not_create_reason_for_missing_attempt(self):
        source,snapshot=self.fixture();snapshot['attempts']=[]
        result=analyze(source,snapshot);old=copy.deepcopy(result['rows'])
        geometry=dict(rows=[dict(candidate='c',symbol='XUSDT',side='long',route='BREAKOUT',
                                  path=dict(state='TARGET_FIRST'))])
        joined=join_price_diagnostic(result,geometry)
        self.assertEqual(joined['rows'],old)
        self.assertEqual(joined['rows'][0]['historical_reason'],'UNKNOWN')

    def test_path_wrong_side_rejected(self):
        source,snapshot=self.fixture()
        geometry=dict(rows=[dict(candidate='c',symbol='XUSDT',side='short',route='BREAKOUT',path=dict(state='TARGET_FIRST'))])
        with self.assertRaises(ValueError):join_price_diagnostic(analyze(source,snapshot),geometry)


if __name__=='__main__':unittest.main()
