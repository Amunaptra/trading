import unittest
from copy import deepcopy
from tools.audit_successor_native_owner_lineage import inspect,analyze
from research_lab.cpc_successor_v1.signal_plan_v2 import digest,candidate_identity,SCHEMA,ENGINE

class NativeOwnerTests(unittest.TestCase):
    def fixture(self):
        cid=candidate_identity('XUSDT','long',299999)
        plan=dict(schema_version=SCHEMA,engine=ENGINE,timeframe='5m',runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,
            economic_validation=False,orders_enabled=False,executable=False,candidate_id=cid,symbol='XUSDT',side='long',close_time=299999,prepared_at_ms=300001,
            expires_at_ms=314999,entry_reference='101.1',stop_price='99',target_price='105',frozen_breakout_level='100',
            join_evidence_id='a'*64,source_evidence_id='d'*64,membership_sha256='b'*64,entry_policy_sha256='c'*64)
        plan['plan_hash']=digest(plan)
        c=dict(candidate_id=cid,symbol='XUSDT',side='long',close_time=299999,versions=dict(membership_sha256='b'*64,entry_policy_sha256='c'*64),
            result=dict(signal_reference=101,stop_price=99,target_price=105,frozen_breakout_level=100,route='CLOSED_5M_BREAKOUT'),market_results=[dict(join=dict(evidence_id='a'*64))])
        binding=dict(signal_plan_hash=plan['plan_hash']);binding['binding_hash']=digest(binding)
        intent=dict(plan_hash=plan['plan_hash'],successor_signal_plan=deepcopy(plan),source_plan=dict(candidate_id=cid,plan_hash=plan['plan_hash'],initial_stop='99',tp1='105'),entry_order_id=12,client_order_id='client',fill_verified=True)
        owner=dict(candidate=cid,symbol='XUSDT',plan_hash=plan['plan_hash'],state='CLOSED',payload=dict(signal_plan=plan,binding=binding,intent=intent,entry_order=dict(orderId=12,clientOrderId='client',executedQty='1',status='FILLED')))
        return c,owner
    def test_exact_owner_with_different_joined_reference_is_valid(self):
        c,o=self.fixture();r=inspect(c,o);self.assertEqual(r['quality'],'SEALED_SOURCE_PLAN_OWNER_MATCH');self.assertTrue(r['recorded_fill_verified'])
    def test_missing_owner_does_not_invent_rejection(self):
        c,o=self.fixture();self.assertEqual(inspect(c,None),dict(quality='NO_DURABLE_RESERVATION_OBSERVED',state=None))
    def test_fixed_stop_change_not_hidden_by_candidate(self):
        c,o=self.fixture();c['result']['stop_price']=98;self.assertIn('fixed_geometry',inspect(c,o)['reason'])
    def test_other_join_same_coin_clock_is_not_identity(self):
        c,o=self.fixture();c['market_results'][0]['join']['evidence_id']='e'*64;self.assertIn('archived_join',inspect(c,o)['reason'])
    def test_bad_binding_seal(self):
        c,o=self.fixture();o['payload']['binding']['binding_hash']='f'*64;self.assertIn('binding_seal',inspect(c,o)['reason'])
    def test_entry_order_id_mismatch(self):
        c,o=self.fixture();o['payload']['entry_order']['orderId']=13;self.assertIn('entry_order',inspect(c,o)['reason'])
    def test_current_lifecycle_and_old_cohort_not_conflated(self):
        c,o=self.fixture();s=dict(rows=[o],canonical_model=dict(rows=[]));r=analyze([c],s,set());self.assertFalse(r['rows'][0]['original170_member']);self.assertEqual(r['groups'][0]['state'],'CLOSED')
    def test_canonical_same_candidate_wrong_plan_fails(self):
        c,o=self.fixture();s=dict(rows=[o],canonical_model=dict(rows=[dict(successor_candidate_id=c['candidate_id'],plan_hash='wrong',symbol='XUSDT',side='long',engine=ENGINE)]))
        with self.assertRaisesRegex(ValueError,'canonical_owner_identity'):analyze([c],s,set())

if __name__=='__main__':unittest.main()
