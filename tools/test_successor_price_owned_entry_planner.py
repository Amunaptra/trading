from pathlib import Path
import tempfile
import json
from unittest import TestCase
from research_lab.cpc_successor_v1.price_owner_reference_store_v3 import PriceReferenceStore
from research_lab.cpc_successor_v1.price_owned_entry_planner_v3 import plan,POLICY_SCHEMA
from research_lab.cpc_successor_v1.price_hierarchy_owner_v3 import VERSION
from tools.test_successor_price_hierarchy_owner import bar,BASE
from tools.test_successor_price_reference_store import reference

POLICY=json.loads((Path(__file__).resolve().parents[1]/'research_lab/config/cpc_successor_price_owned_research_v3.json').read_text())

class PricePlannerTests(TestCase):
    def test_physical_cross_does_not_require_a_confirmed_two_turn_parent(self):
        role_policy=dict(POLICY,stop_basis='CURRENT_CLOSED_3X5M_ENVELOPE',
            price_owner_role='CONTEXT_NOT_MANDATORY_ENTRY_PERMISSION',
            frozen_range_role='TRIGGER_AND_CONTEXT_NOT_TARGET_VETO')
        for mirror,side,level,far in ((False,'long','104','140'),(True,'short','96','60')):
            folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
            store=PriceReferenceStore(Path(folder.name)/'state.sqlite3');items=[]
            for i in range(5):
                raw=bar(i,mirror);o,l,h,c=100+i,99+i,102+i,101+i
                raw.update(open=200-o,low=200-h,high=200-l,close=200-c) if mirror else raw.update(open=o,low=l,high=h,close=c)
                items.append(dict(symbol='TESTUSDT',bar=raw,as_of_ms=raw['close_time']))
            items[0]['context_close']=BASE;items[0]['references']=[reference(side,level)]
            store.apply_batch(items);at=items[-1]['as_of_ms']+1
            result=plan(store,symbol='TESTUSDT',side=side,as_of_ms=at,policy=role_policy,
                confirmed_barriers=[dict(price=far,confirmed_at_ms=BASE)])
            self.assertEqual(result['status'],'PRICE_OWNED_GEOMETRY_PROPOSAL_NOT_MARKET_ADMITTED',result)
            self.assertFalse(result['active_structural_owner'])
            self.assertEqual(result['owner_id_kind'],'ORIGINAL_CLOSED_PRICE_EVENT')
            self.assertFalse(any(t['fresh_owner_birth'] for t in result['trigger_evidence']))

    def test_range_context_is_retained_without_becoming_automatic_target_veto(self):
        store,at=self.source()
        store.apply_batch([dict(symbol='TESTUSDT',as_of_ms=at,references=[reference(price='107')])])
        result=plan(store,symbol='TESTUSDT',side='long',as_of_ms=at,
            policy=dict(POLICY,frozen_range_role='TRIGGER_AND_CONTEXT_NOT_TARGET_VETO'),
            confirmed_barriers=[dict(price=140,confirmed_at_ms=BASE)])
        self.assertEqual(result['status'],'PRICE_OWNED_GEOMETRY_PROPOSAL_NOT_MARKET_ADMITTED',result)
        self.assertTrue(result['known_ahead_range_context'])
        self.assertEqual(result['nearest_known_ahead_reference']['price'],'140')

    def test_financial_stop_is_explicit_and_independent_of_setup_identity(self):
        for mirror,side,far in ((False,'long',140),(True,'short',60)):
            store,at=self.source(mirror)
            args=dict(symbol='TESTUSDT',side=side,as_of_ms=at,
                confirmed_barriers=[dict(price=far,confirmed_at_ms=BASE)])
            origin=plan(store,policy=POLICY,**args)
            isolated=plan(store,policy=dict(POLICY,stop_basis='CURRENT_CLOSED_3X5M_ENVELOPE'),**args)
            self.assertEqual(origin['owner_id'],isolated['owner_id'])
            self.assertEqual(origin['original_owner_first_cross'],isolated['original_owner_first_cross'])
            self.assertNotEqual(origin['proposal_id'],isolated['proposal_id'])
            rows=store.load('TESTUSDT',as_of_ms=at).price.parent.recent[-3:]
            expected=min(r.low for r in rows) if side=='long' else max(r.high for r in rows)
            from decimal import Decimal
            self.assertEqual(Decimal(isolated['stop_price']),Decimal(str(expected)))
            self.assertEqual(isolated['financial_stop_evidence']['source_closes'],[r.close_time for r in rows])
            self.assertFalse(isolated['eligible_for_execution'])

    def test_unknown_financial_stop_basis_is_not_guessed(self):
        store,at=self.source()
        result=plan(store,symbol='TESTUSDT',side='long',as_of_ms=at,
            policy=dict(POLICY,stop_basis='GUESS_FROM_OWNER'))
        self.assertEqual(result['status'],'UNAVAILABLE')

    def test_warm_birth_and_duplicate_cannot_be_promoted_to_forward_entry(self):
        store,at=self.source()
        # Independent warm-up state, even when its final bar contains a birth.
        other=PriceReferenceStore(store.path.parent/'warm.sqlite3')
        items=[dict(symbol='TESTUSDT',bar=bar(i),as_of_ms=bar(i)['close_time'],emit_new_events=False) for i in range(9)]
        items[0]['context_close']=BASE;other.apply_batch(items)
        self.assertEqual(plan(other,symbol='TESTUSDT',side='long',as_of_ms=at,policy=POLICY)['status'],'WAIT_FORWARD_PRICE_EVENT')
        other.apply_batch([dict(symbol='TESTUSDT',bar=bar(8),as_of_ms=at,emit_new_events=True)])
        self.assertIsNone(other.forward_close('TESTUSDT'))

    def test_existing_owned_retest_is_allowed_without_new_birth_or_peak_recross(self):
        for mirror,side,level,far in ((False,'long','112',140),(True,'short','88',60)):
            store,at=self.source(mirror)
            store.apply_batch([dict(symbol='TESTUSDT',as_of_ms=at,references=[reference(side,level)])])
            store.apply_batch([dict(symbol='TESTUSDT',bar=bar(i,mirror),as_of_ms=bar(i,mirror)['close_time']) for i in range(9,15)])
            raw=bar(15,mirror)
            raw.update(open=113,high=114,low=111.5,close=113.5) if not mirror else raw.update(open=87,high=88.5,low=86,close=86.5)
            store.apply_batch([dict(symbol='TESTUSDT',bar=raw,as_of_ms=raw['close_time'])])
            result=plan(store,symbol='TESTUSDT',side=side,as_of_ms=raw['close_time']+1,policy=POLICY,
                confirmed_barriers=[dict(price=far,confirmed_at_ms=BASE)])
            self.assertEqual(result['status'],'PRICE_OWNED_GEOMETRY_PROPOSAL_NOT_MARKET_ADMITTED',result)
            self.assertTrue(any(t['route']=='ACTIVE_REFERENCE_SINGLE_BAR_REJECTION' for t in result['trigger_evidence']))
            self.assertFalse(any(t['fresh_owner_birth'] for t in result['trigger_evidence']))

    def test_context_refresh_does_not_create_new_proposal_identity(self):
        store,at=self.source()
        store.apply_batch([dict(symbol='TESTUSDT',bar=bar(i),as_of_ms=bar(i)['close_time']) for i in range(9,15)])
        at=bar(14)['close_time']+1;args=dict(symbol='TESTUSDT',side='long',as_of_ms=at,policy=POLICY,
            confirmed_barriers=[dict(price=140,confirmed_at_ms=BASE)])
        before=plan(store,**args)
        update=store.apply_batch([dict(symbol='TESTUSDT',context_close=BASE+3600000,as_of_ms=at)])[0]
        after=plan(store,**args)
        self.assertEqual(before['proposal_id'],after['proposal_id'])
        self.assertEqual(before['original_expires_at_ms'],after['original_expires_at_ms'])
        self.assertEqual(update['new_events'],())

    def source(self,mirror=False):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        store=PriceReferenceStore(Path(folder.name)/'state.sqlite3')
        items=[dict(symbol='TESTUSDT',bar=bar(i,mirror),as_of_ms=bar(i,mirror)['close_time']) for i in range(9)]
        items[0]['context_close']=BASE;store.apply_batch(items)
        return store,bar(8,mirror)['close_time']+1

    def test_mirrored_price_birth_geometry_has_no_order_authority(self):
        for mirror,side,far in ((False,'long',140),(True,'short',60)):
            store,at=self.source(mirror)
            result=plan(store,symbol='TESTUSDT',side=side,as_of_ms=at,policy=POLICY,
                confirmed_barriers=[dict(price=far,confirmed_at_ms=BASE)])
            self.assertEqual(result['status'],'PRICE_OWNED_GEOMETRY_PROPOSAL_NOT_MARKET_ADMITTED',result)
            self.assertTrue(any(r['fresh_owner_birth'] for r in result['trigger_evidence']))
            self.assertFalse(result['eligible_for_execution']);self.assertFalse(result['economic_validation'])

    def test_known_parent_bound_not_lost_or_called_free_room(self):
        store,at=self.source()
        store.apply_batch([dict(symbol='TESTUSDT',as_of_ms=at,references=[reference(price='107')])])
        result=plan(store,symbol='TESTUSDT',side='long',as_of_ms=at,policy=POLICY,
            confirmed_barriers=[dict(price=140,confirmed_at_ms=BASE)])
        self.assertEqual(result['status'],'WAIT_KNOWN_GEOMETRY')
        self.assertEqual(result['nearest_known_ahead_reference']['price'],'107')

    def test_expired_original_price_not_renewed(self):
        store,at=self.source()
        result=plan(store,symbol='TESTUSDT',side='long',as_of_ms=at+15000,policy=POLICY)
        self.assertEqual(result['status'],'STALE_ORIGINAL_PRICE_EVENT')

    def test_repeat_projection_keeps_original_identity_and_expiry(self):
        store,at=self.source();args=dict(symbol='TESTUSDT',side='long',policy=POLICY,
            confirmed_barriers=[dict(price=140,confirmed_at_ms=BASE)])
        a=plan(store,as_of_ms=at,**args);b=plan(store,as_of_ms=at+100,**args)
        self.assertEqual(a['proposal_id'],b['proposal_id']);self.assertEqual(a['original_expires_at_ms'],b['original_expires_at_ms'])

    def test_policy_or_future_barrier_never_silently_admitted(self):
        store,at=self.source()
        for changes in ({'price_owner_contract':'wrong'},{'execution_authority':'V4'},{'original_close_deadline_ms':300000}):
            self.assertEqual(plan(store,symbol='TESTUSDT',side='long',as_of_ms=at,policy=dict(POLICY,**changes))['status'],'UNAVAILABLE')
        self.assertEqual(plan(store,symbol='TESTUSDT',side='long',as_of_ms=at,policy=POLICY,
            confirmed_barriers=[dict(price=140,confirmed_at_ms=at+1)])['status'],'UNAVAILABLE')
