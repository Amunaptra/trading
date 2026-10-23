import copy
import json
import unittest
from research_lab.cpc_successor_v1.setup_lifecycle_v3 import FIVE
from research_lab.cpc_successor_v1 import setup_owner_v3 as owner


def bar(i,o=100,h=101,l=99,c=100):
    return dict(close_time=(i+1)*FIVE-1,open=o,high=h,low=l,close=c)


class SetupOwnerTests(unittest.TestCase):
    def seed(self,side='long'):
        return owner.create_owner('TESTUSDT',side,[bar(i) for i in range(12)],
            context_close=12*FIVE-1,as_of_ms=12*FIVE-1)

    def feed(self,state,row):return owner.consume_bar(state,row,as_of_ms=row['close_time'])

    def test_context_refresh_never_reseeds_both_sides(self):
        for side in ('long','short'):
            state=self.feed(self.seed(side),bar(12,100,104,96,103 if side=='long' else 97))
            for i in range(13,25):
                state=self.feed(state,bar(i,103,105,102,104) if side=='long' else bar(i,97,98,95,96))
            before=state.state
            state=owner.refresh_context(state,24*FIVE-1,as_of_ms=25*FIVE-1)
            self.assertIs(before,state.state)
            self.assertEqual('CONTINUING_OLD_CROSS',state.state.phase)
            self.assertEqual(13*FIVE-1,state.state.first_cross)

    def test_restart_every_bar_equals_uninterrupted(self):
        for side in ('long','short'):
            continuous=recovered=self.seed(side)
            rows=([bar(12,100,104,99,103),bar(13,103,104,100.5,102),bar(14,102,106,101.5,105)]
                if side=='long' else [bar(12,100,101,96,97),bar(13,97,99.5,96,98),bar(14,98,98.5,94,95)])
            for row in rows:
                continuous=self.feed(continuous,row);recovered=self.feed(recovered,row)
                recovered=owner.restore_checkpoint(json.loads(json.dumps(owner.checkpoint(recovered))),
                    as_of_ms=row['close_time'])
                self.assertEqual(continuous,recovered)
            self.assertEqual('CLOSED_RETEST_RESUME',recovered.state.phase)

    def test_duplicate_after_restart_does_not_emit_second_revision(self):
        row=bar(12,100,104,99,103);state=self.feed(self.seed(),row)
        recovered=owner.restore_checkpoint(owner.checkpoint(state),as_of_ms=row['close_time'])
        self.assertIs(recovered,self.feed(recovered,row))

    def test_gap_or_conflict_not_silently_reseeded(self):
        state=self.feed(self.seed(),bar(12,100,104,99,103))
        for row in (bar(14),bar(12,100,105,99,104)):
            with self.assertRaises(ValueError):self.feed(state,row)
        with self.assertRaises(ValueError):owner.replace_failed_seed(state,[bar(i) for i in range(13,25)],as_of_ms=25*FIVE-1)

    def test_failed_seed_requires_separate_post_failure_bars(self):
        state=self.feed(self.seed(),bar(12,100,104,99,103))
        state=self.feed(state,bar(13,103,104,99,100))
        with self.assertRaises(ValueError):owner.replace_failed_seed(state,[bar(i) for i in range(12,24)],as_of_ms=24*FIVE-1)
        new=owner.replace_failed_seed(state,[bar(i) for i in range(14,26)],as_of_ms=26*FIVE-1)
        self.assertNotEqual(state.state.setup_id,new.state.setup_id)
        self.assertEqual('OBSERVED_RANGE_NOT_QUALIFIED_BASE',new.state.phase)
        self.assertFalse(owner.owner_evidence(new)['eligible_for_execution'])

    def test_corrupt_future_or_inconsistent_checkpoint_rejected(self):
        state=self.feed(self.seed(),bar(12,100,104,99,103));checkpoint=owner.checkpoint(state)
        changed=copy.deepcopy(checkpoint);changed['state']['first_cross']+=FIVE
        with self.assertRaises(ValueError):owner.restore_checkpoint(changed,as_of_ms=13*FIVE-1)
        changed['checkpoint_sha256']=owner.digest({k:v for k,v in changed.items() if k!='checkpoint_sha256'})
        with self.assertRaises(ValueError):owner.restore_checkpoint(changed,as_of_ms=13*FIVE-1)
        with self.assertRaises(ValueError):owner.restore_checkpoint(checkpoint,as_of_ms=12*FIVE-1)

    def test_checkpoint_bounded_after_long_running_episode(self):
        state=self.feed(self.seed(),bar(12,100,104,99,103));initial=len(json.dumps(owner.checkpoint(state)))
        for i in range(13,1013):state=self.feed(state,bar(i,103,105,102,104))
        self.assertEqual(12,len(owner.checkpoint(state)['seed']))
        self.assertEqual(24,len(owner.checkpoint(state)['recent']))
        self.assertLess(len(json.dumps(owner.checkpoint(state))),initial+3000)

    def test_context_future_or_rewind_rejected(self):
        state=self.seed()
        with self.assertRaises(ValueError):owner.refresh_context(state,24*FIVE-1,as_of_ms=12*FIVE-1)
        state=owner.refresh_context(state,24*FIVE-1,as_of_ms=24*FIVE-1)
        with self.assertRaises(ValueError):owner.refresh_context(state,12*FIVE-1,as_of_ms=24*FIVE-1)


if __name__=='__main__':unittest.main()
