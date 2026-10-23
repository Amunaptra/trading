import copy
from dataclasses import asdict
import json
import unittest
from research_lab.cpc_successor_v1 import price_hierarchy_owner_v3 as owner
from research_lab.cpc_successor_v1 import setup_hierarchy_v3 as hierarchy

BASE=3599999
VALUES=[(100,101,99),(102,103,101),(104,105,103),(102,103,101),(100,101,99),
        (98,99,97),(100,101,99),(102,103,101),(106,107,105),(110,112,109),
        (111,111.5,110),(109,110,108),(111,111.5,110),(112,112.5,111),
        (113,114,112),(107,108,106),(114,115,113),(96,97,95)]


def bar(i,mirror=False):
    c,h,l=VALUES[i] if i<len(VALUES) else (113,114,112)
    if mirror:c,h,l=200-c,200-l,200-h
    end=BASE+(i+1)*300000
    return dict(close_time=end,open_time=end-299999,open=c,high=h,low=l,close=c,closed=True)


def rehash(value):
    result=copy.deepcopy(value)
    result['checkpoint_sha256']=owner.digest({k:v for k,v in result.items() if k!='checkpoint_sha256'})
    return result


class OwnerTests(unittest.TestCase):
    def seed(self):return owner.create('TESTUSDT',context_close=BASE,as_of_ms=BASE)

    def run_to(self,n,mirror=False):
        state=self.seed()
        for i in range(n+1):state=owner.consume(state,bar(i,mirror),as_of_ms=bar(i)['close_time']).owner
        return state

    def test_price_hierarchy_rules_preserved_mirrored(self):
        for mirror,side in ((False,'long'),(True,'short')):
            state=self.seed();plain=hierarchy.create('TESTUSDT')
            for i in range(18):
                raw=bar(i,mirror);plain=hierarchy.advance(plain,raw,as_of_ms=raw['close_time'])
                transition=owner.consume(state,raw,as_of_ms=raw['close_time']);state=transition.owner
                for name in ('long','short','turns','ambiguous_pivots'):
                    self.assertEqual(getattr(plain.parent,name),getattr(state.price.parent,name))
                self.assertEqual(plain.long_child,state.price.long_child)
                self.assertEqual(plain.short_child,state.price.short_child)
                self.assertEqual(plain.events,transition.new_events)
            self.assertIsNotNone(getattr(state.price,side+'_child').failed_at)

    def test_context_refresh_never_reseeds_or_reemits(self):
        state=self.run_to(14);price=state.price
        changed=owner.refresh_context(state,BASE+7200000,as_of_ms=BASE+7200000)
        self.assertIs(changed.price,price)
        self.assertEqual(changed.price_revision,state.price_revision)

    def test_duplicate_birth_after_restart_has_no_new_events(self):
        state=self.run_to(14)
        self.assertTrue(any(e['kind']=='CHILD_BIRTH' for e in state.price.events))
        state=owner.restore(owner.checkpoint(state),as_of_ms=bar(14)['close_time'])
        duplicate=owner.consume(state,bar(14),as_of_ms=bar(14)['close_time'])
        self.assertIs(duplicate.owner,state);self.assertFalse(duplicate.new_events)
        self.assertFalse(duplicate.consumed_new_price)

    def test_restart_every_bar_is_exact(self):
        for mirror in (False,True):
            plain=recovered=self.seed()
            for i in range(18):
                raw=bar(i,mirror);at=raw['close_time']
                plain=owner.consume(plain,raw,as_of_ms=at).owner
                recovered=owner.consume(recovered,raw,as_of_ms=at).owner
                recovered=owner.restore(json.loads(json.dumps(owner.checkpoint(recovered))),as_of_ms=at)
                self.assertEqual(plain,recovered)

    def test_origin_survives_more_than_cache_and_hour_windows(self):
        state=self.run_to(14);origin=state.price.parent.long
        for i in range(15,335):
            raw=bar(i);raw.update(open=113,high=114,low=112,close=113)
            state=owner.consume(state,raw,as_of_ms=raw['close_time']).owner
            state=owner.restore(owner.checkpoint(state),as_of_ms=raw['close_time'])
        self.assertEqual(state.price.parent.long.identity,origin.identity)
        self.assertEqual(state.price.parent.long.first_cross,origin.first_cross)
        self.assertEqual(len(state.price.parent.recent),5)
        self.assertLess(len(json.dumps(owner.checkpoint(state)).encode()),owner.BOUND)

    def test_gap_and_same_clock_conflict_are_not_reseeded(self):
        state=self.run_to(8)
        with self.assertRaises(ValueError):owner.consume(state,bar(10),as_of_ms=bar(10)['close_time'])
        bad=bar(8);bad.update(close=106.5)
        with self.assertRaises(ValueError):owner.consume(state,bad,as_of_ms=bad['close_time'])

    def test_financial_metadata_does_not_change_price_owner(self):
        state=self.run_to(7);raw=bar(8)
        altered=dict(raw,stop_price=0.01,target_price=900,regime='changed',outcome='stop',risk=100)
        self.assertEqual(owner.consume(state,raw,as_of_ms=raw['close_time']),
                         owner.consume(state,altered,as_of_ms=raw['close_time']))

    def test_corrupted_checksum_rejected(self):
        state=self.run_to(8);snapshot=owner.checkpoint(state)
        snapshot['owner']['price_revision']+=1
        with self.assertRaises(ValueError):owner.restore(snapshot,as_of_ms=bar(8)['close_time'])

    def test_rehashed_future_turn_rejected(self):
        snapshot=owner.checkpoint(self.run_to(14))
        snapshot['owner']['price']['parent']['turns'][-1]['confirmed_at']=bar(16)['close_time']
        with self.assertRaises(ValueError):owner.restore(rehash(snapshot),as_of_ms=bar(14)['close_time'])

    def test_rehashed_wrong_parent_identity_rejected(self):
        snapshot=owner.checkpoint(self.run_to(14))
        snapshot['owner']['price']['parent']['long']['identity']='0'*64
        with self.assertRaises(ValueError):owner.restore(rehash(snapshot),as_of_ms=bar(14)['close_time'])

    def test_rehashed_capability_promotion_rejected(self):
        snapshot=owner.checkpoint(self.run_to(14));snapshot['execution_authority']='V4'
        with self.assertRaises(ValueError):owner.restore(rehash(snapshot),as_of_ms=bar(14)['close_time'])

    def test_empty_owner_roundtrip(self):
        state=self.seed();self.assertEqual(state,owner.restore(owner.checkpoint(state),as_of_ms=BASE))

    def test_future_context_observation_rewind_rejected(self):
        state=self.run_to(14)
        with self.assertRaises(ValueError):owner.refresh_context(state,BASE,as_of_ms=BASE)

    def test_historical_replaced_child_does_not_require_current_old_parent(self):
        state=self.run_to(14);snapshot=owner.checkpoint(state)
        raw=snapshot['owner']['price'];old=asdict(state.price.long_child)
        raw['long_child']=None;raw['parent']['long']=None
        raw['events']=[dict(kind='CHILD_PARENT_REPLACED',side='long',owner=old)]
        recovered=owner.restore(rehash(snapshot),as_of_ms=bar(14)['close_time'])
        self.assertIsNone(recovered.price.long_child)
        self.assertEqual(recovered.price.events[0]['owner'],old)

    def test_historical_replaced_child_future_turn_is_rejected(self):
        state=self.run_to(14);snapshot=owner.checkpoint(state)
        raw=snapshot['owner']['price'];old=asdict(state.price.long_child)
        raw['long_child']=None;raw['parent']['long']=None
        old['origin']['confirmed_at']=bar(16)['close_time']
        raw['events']=[dict(kind='CHILD_PARENT_REPLACED',side='long',owner=old)]
        with self.assertRaises(ValueError):owner.restore(rehash(snapshot),as_of_ms=bar(14)['close_time'])


if __name__=='__main__':unittest.main()
