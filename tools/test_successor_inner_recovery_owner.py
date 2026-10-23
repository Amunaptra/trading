import copy
from dataclasses import asdict
import json
import unittest
from tools.observe_successor_inner_recovery import create,advance,checkpoint,restore,digest
from tools.test_successor_inner_recovery import fixture,next_bar
from tools.probe_successor_inner_recovery import seal,FIVE


def consume(rows,owner=None):
    owner=create('TESTUSDT') if owner is None else owner;records=[]
    for raw in rows:
        owner=advance(owner,raw,as_of_ms=raw['close_time']);records.extend(owner.records)
    return owner,records


def append_prices(owner,values):
    rows=[];at=owner.recent[-1].close_time+1
    for i,v in enumerate(values):
        rows.append(dict(open_time=at+i*FIVE,close_time=at+(i+1)*FIVE-1,
                         open=v,high=v+.2,low=v-.2,close=v,closed=True))
    return rows


class OwnerTests(unittest.TestCase):
    def test_unicode_archive_uses_producer_utf8_canonical_not_owner_json(self):
        from tools.analyze_successor_inner_recovery_cohort import archive_digest
        from research_lab.cpc_successor_v1.segmented_audit_v2 import canonical
        import hashlib
        value={'symbol':'哈基米USDT','value':3}
        self.assertEqual(hashlib.sha256(canonical(value)).hexdigest(),archive_digest(value))
        self.assertNotEqual(digest(value),archive_digest(value))
    def test_full_prefix_static_equivalence_both_sides(self):
        for side in ('long','short'):
            rows=fixture(side);owner,records=consume(rows)
            static=seal(owner.symbol,side,rows,as_of_ms=rows[-1]['close_time'])['event']
            self.assertEqual(static,getattr(owner,side))
            self.assertEqual(1,sum(r['kind']=='EVENT_BIRTH' for r in records))

    def test_same_counterattempt_extension_suppressed_after_stop_not_resurrected(self):
        owner,records=consume(fixture());original=owner.long
        # Equal104 neighboring high prevents an intervening confirmed HIGH;
        # this is genuinely same-kind extension, not a distinct new episode.
        new,records=consume(append_prices(owner,[101,104,105]),owner)
        self.assertEqual(original.event_id,new.long.event_id)
        self.assertEqual(original.stop,new.long.stop)
        self.assertEqual('PRE_TRIGGER_STOP_INVALIDATED',new.long.phase)
        self.assertEqual(1,sum(r['kind']=='SUPPRESSED_SAME_COUNTERATTEMPT_VARIANT' for r in records))
        self.assertFalse(any(r['kind']=='EVENT_BIRTH' for r in records))

    def test_restart_roundtrip_identical_future_record_stream(self):
        owner,_=consume(fixture());payload=json.loads(json.dumps(checkpoint(owner)))
        restored=restore(payload,as_of_ms=owner.last_received_at)
        self.assertEqual(digest(checkpoint(owner)),digest(checkpoint(restored)))
        rows=append_prices(owner,[103,101,104,105,108])
        a,ar=consume(rows,owner);b,br=consume(rows,restored)
        self.assertEqual(digest(ar),digest(br));self.assertEqual(digest(checkpoint(a)),digest(checkpoint(b)))

    def test_distinct_nested_episode_replacement_is_explicit_not_loss(self):
        owner,_=consume(fixture());old=owner.long
        rows=append_prices(owner,[105,106,106.5,105,104,103,104,105,106,105.6,105.4,105,105.5,106])
        rows[2]['high']=108.2  # high pivot while close remains below old inner107.2
        new,records=consume(rows,owner)
        self.assertNotEqual(old.event_id,new.long.event_id)
        replaced=[r for r in records if r['kind']=='EVENT_PHASE' and r['event']['phase']=='REPLACED_BY_DISTINCT_EPISODE']
        self.assertEqual(1,len(replaced));self.assertEqual(old.event_id,replaced[0]['event']['event_id'])
        self.assertEqual('PENDING_INNER_RECOVERY',new.long.phase)

    def test_dual_turn_order_clears_future_ancestry_not_frozen_geometry(self):
        owner,_=consume(fixture());original=owner.long
        rows=append_prices(owner,[105,105,106]);rows[0].update(high=200,low=90)
        new,records=consume(rows,owner)
        self.assertEqual((),new.turns)
        self.assertEqual(original.event_id,new.long.event_id)
        self.assertEqual(original.stop,new.long.stop)
        self.assertEqual(1,sum(r['kind']=='DUAL_TURN_UNKNOWN_ANCESTRY' for r in records))

    def test_duplicate_conflict_gap_future_receipt(self):
        rows=fixture();owner,_=consume(rows)
        self.assertIs(owner,advance(owner,rows[-1],as_of_ms=rows[-1]['close_time']))
        for row in (dict(rows[-1],close=103),dict(next_bar(owner.long,105),received_at_ms=999999999),
                    dict(next_bar(owner.long,105),close_time=owner.recent[-1].close_time+2*FIVE)):
            with self.assertRaises(ValueError):advance(owner,row,as_of_ms=row['close_time'])

    def test_state_bounded_and_unknown_initial_history_not_fabricated(self):
        owner,_=consume(fixture()[-5:]);self.assertIsNone(owner.long);self.assertIsNone(owner.short)
        owner,_=consume(append_prices(owner,[104]*1000),owner)
        self.assertEqual(5,len(owner.recent));self.assertLessEqual(len(owner.turns),6)
        self.assertLess(len(json.dumps(checkpoint(owner))),65536)

    def test_checkpoint_corruption_authority_and_geometry_reject(self):
        owner,_=consume(fixture())
        value=checkpoint(owner);value['owner']['long']['stop']+=1
        with self.assertRaises(ValueError):restore(value,as_of_ms=owner.last_received_at)
        value['sha256']=digest({k:v for k,v in value.items() if k!='sha256'})
        with self.assertRaises(ValueError):restore(value,as_of_ms=owner.last_received_at)
        value=checkpoint(owner);value['runtime_authority']='V4'
        value['sha256']=digest({k:v for k,v in value.items() if k!='sha256'})
        with self.assertRaises(ValueError):restore(value,as_of_ms=owner.last_received_at)


if __name__=='__main__':unittest.main()
