from copy import deepcopy
from contextlib import closing
from pathlib import Path
import tempfile
import sqlite3
from unittest import TestCase
from research_lab.cpc_successor_v1.price_owner_reference_store_v3 import PriceReferenceStore,price_key
from research_lab.cpc_successor_v1 import price_hierarchy_owner_v3 as owner
from tools.test_successor_price_hierarchy_owner import bar,BASE

def reference(side='long',price='112',context=BASE,observed=BASE+1):
    return dict(schema_version='CPCSuccessorEntryWindowV2',symbol='TESTUSDT',side=side,
        decision_time=context,base_close_time=context,as_of_ms=observed,frozen_breakout_level=price,
        runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False)

def window(side='long'):
    return dict(schema_version='CPCSuccessorEntryWindowV2',symbol='TESTUSDT',side=side,pattern_observed=True,
        decision_time=BASE+3600000,signal_close_time=BASE+3900000,signal_reference='110',
        stop_price='100' if side=='long' else '120',barrier_price='140' if side=='long' else '80')

class PriceStoreTests(TestCase):
    def test_unpublished_event_survives_restart_without_new_birth_or_clock(self):
        s=self.store();items=[dict(symbol='TESTUSDT',bar=bar(i),as_of_ms=bar(i)['close_time']) for i in range(9)]
        items[0]['context_close']=BASE;s.apply_batch(items)
        reopened=PriceReferenceStore(s.path)
        saved=reopened.pending_events(first_close=BASE,last_close=bar(8)['close_time'])
        self.assertTrue(saved)
        reopened.apply_batch([dict(symbol='TESTUSDT',bar=bar(8),as_of_ms=bar(8)['close_time'])])
        self.assertEqual(saved,reopened.pending_events(first_close=BASE,last_close=bar(8)['close_time']))
        identities=[r['event_id'] for r in saved];reopened.acknowledge_events(identities)
        reopened.acknowledge_events(identities)
        self.assertEqual(reopened.pending_events(first_close=BASE,last_close=bar(8)['close_time']),[])
        self.assertTrue(all(r['source']['execution_authority']=='NONE' for r in saved))

    def test_foreign_database_not_modified(self):
        s=self.store();other=s.path.parent/'other.sqlite3'
        with closing(sqlite3.connect(other)) as db:
            db.execute('CREATE TABLE other_project(value TEXT)');db.commit()
        before=other.read_bytes()
        with self.assertRaisesRegex(ValueError,'foreign_database'):PriceReferenceStore(other)
        self.assertEqual(before,other.read_bytes())

    def store(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        return PriceReferenceStore(Path(folder.name)/'source.sqlite3')

    def seed(self,s):
        items=[dict(symbol='TESTUSDT',context_close=BASE,bar=bar(i),as_of_ms=bar(i)['close_time'],
            emit_new_events=False,references=[reference()] if i==0 else []) for i in range(9)]
        return s.apply_batch(items)[-1]['owner']

    def test_hour_refresh_retains_price_owner_and_old_boundary_across_restart(self):
        s=self.store();before=self.seed(s);at=BASE+4000000
        result=s.apply_batch([dict(symbol='TESTUSDT',context_close=BASE+3600000,as_of_ms=at)])[0]
        self.assertEqual(before.price,result['owner'].price);self.assertEqual(result['new_events'],())
        restarted=PriceReferenceStore(s.path)
        self.assertEqual(result['owner'],restarted.load('TESTUSDT',as_of_ms=at))
        coverage=restarted.coverage(window(),as_of_ms=at)
        self.assertEqual(coverage['known_reference_distance_r'],'0.2')
        self.assertFalse(coverage['coverage_complete']);self.assertFalse(coverage['eligible_for_execution'])

    def test_context_and_reference_only_never_emit_price_birth(self):
        s=self.store();self.seed(s);at=BASE+4000000
        r=s.apply_batch([dict(symbol='TESTUSDT',context_close=BASE+3600000,as_of_ms=at,
            references=[reference(context=BASE+3600000,observed=BASE+3600001,price='109')])])[0]
        self.assertEqual(r['new_events'],());self.assertEqual(r['owner'].price_revision,9)
        self.assertEqual(s.coverage(window(),as_of_ms=at)['known_reference_distance_r'],'0.2')

    def test_failed_batch_rolls_back_price_and_reference_together(self):
        s=self.store();before=self.seed(s);at=bar(9)['close_time']
        with self.assertRaises(ValueError):s.apply_batch([
            dict(symbol='TESTUSDT',bar=bar(9),as_of_ms=at),
            dict(symbol='TESTUSDT',as_of_ms=at,references=[reference(price='113')])])
        self.assertEqual(before,s.load('TESTUSDT',as_of_ms=at))

    def test_unsupported_authority_future_reference_and_receipt_rejected(self):
        s=self.store();self.seed(s)
        for change in ({'execution_authority':'V4'},{'as_of_ms':10**15},{'frozen_breakout_level':'NaN'}):
            with self.assertRaises(ValueError):s.apply_batch([dict(symbol='TESTUSDT',as_of_ms=BASE+4000000,
                references=[dict(reference(),**change)])])
        with self.assertRaises(ValueError):s.apply_batch([dict(symbol='TESTUSDT',as_of_ms=bar(9)['close_time'],
            bar=dict(bar(9),received_at_ms=bar(9)['close_time']+100))])

    def test_warm_history_and_duplicate_bar_do_not_expose_cached_birth(self):
        s=self.store();state=self.seed(s)
        r=s.apply_batch([dict(symbol='TESTUSDT',bar=bar(8),as_of_ms=bar(8)['close_time'])])[0]
        self.assertEqual(r['owner'],state);self.assertEqual(r['new_events'],())

    def test_decimal_order_and_mirrored_nearest_reference_without_float_rounding(self):
        a=price_key('1.00000000000000000001');b=price_key('1.00000000000000000002')
        self.assertLess(a[1:],b[1:]);self.assertEqual(price_key('112.000'),price_key('112'))
        s=self.store();self.seed(s);at=BASE+4000000
        s.apply_batch([dict(symbol='TESTUSDT',as_of_ms=at,references=[reference('short','108')])])
        self.assertEqual(s.coverage(window('short'),as_of_ms=at)['known_reference_distance_r'],'0.2')

    def test_same_context_conflict_not_overwritten_and_missing_history_not_clear(self):
        s=self.store();self.seed(s);at=BASE+4000000
        with self.assertRaises(ValueError):s.apply_batch([dict(symbol='TESTUSDT',as_of_ms=at,references=[reference(price='111')])])
        empty=self.store()
        self.assertEqual(empty.coverage(window(),as_of_ms=at)['quality'],'UNAVAILABLE')

    def test_existing_pure_actor_price_rules_unchanged(self):
        s=self.store();pure=owner.create('TESTUSDT',context_close=BASE,as_of_ms=BASE)
        for i in range(18):
            raw=bar(i);pure=owner.consume(pure,raw,as_of_ms=raw['close_time']).owner
            item=dict(symbol='TESTUSDT',bar=raw,as_of_ms=raw['close_time'])
            if i==0:item['context_close']=BASE
            before=deepcopy(item);r=s.apply_batch([item])[0]
            self.assertEqual(r['owner'],pure);self.assertEqual(item,before)
