"""Price-event discovery invariants; no fitted filters or execution authority."""
import copy
import importlib
import unittest
from tools.test_successor_geometry_owner_chain import name
module=importlib.import_module(name+'.event_range_v3')
FIVE=module.FIVE


def stream(side='long',shift=0):
    # Different confirmed extrema form a range; it crosses on a later close.
    prices=[(100,101,99,100),(100,102,99,100),(100,105,99,101),
        (101,102,99,100),(100,102,98,100),(100,102,95,99),
        (99,102,98,100),(100,102,99,100),(100,106,99,105.5),
        (105.5,107,105,106),(106,106,99,100)]
    out=[]
    for i,(o,h,l,c) in enumerate(prices):
        if side=='short':o,h,l,c=200-o,200-l,200-h,200-c
        out.append(dict(open_time=(i+shift)*FIVE,close_time=(i+shift+1)*FIVE-1,open=o,high=h,low=l,close=c))
    return out


def states(rows,restart=False):
    state=module.create('TESTUSDT');out=[]
    for b in rows:
        state=module.advance(state,b,as_of_ms=b['close_time'])
        if restart:state=module.restore(module.checkpoint(state),as_of_ms=b['close_time'])
        out.append(state)
    return out


class EventRangeTests(unittest.TestCase):
    def test_new_price_structure_after_cross_creates_child_not_hourly_refresh(self):
        for side in ('long','short'):
            rows=stream(side)[:9]
            price_rows=[(105.5,107,105,106),(106,107.5,105,106),
                (106,110,105,107),(107,108,105,106),(106,108,104,106),
                (106,108,103,106),(106,108,104,106),(106,108,105,106)]
            for i,(o,h,l,c) in enumerate(price_rows,9):
                if side=='short':o,h,l,c=200-o,200-l,200-h,200-c
                rows.append(dict(open_time=i*FIVE,close_time=(i+1)*FIVE-1,open=o,high=h,low=l,close=c))
            path=states(rows,True);parent=path[8].active;child=path[-1].active
            self.assertEqual(path[-1].event,'SEPARATE_POST_CROSS_RANGE_FORMED_NOT_QUALIFIED_BASE')
            self.assertEqual(child.parent_setup_id,parent.setup_id)
            self.assertNotEqual(child.setup_id,parent.setup_id)
            self.assertGreater(min(child.upper.pivot_at,child.lower.pivot_at),parent.first_cross)
            self.assertIsNone(child.first_cross)

    def test_first_cross_has_prior_two_sided_confirmation_both_sides(self):
        for side in ('long','short'):
            path=states(stream(side))
            events=[s for s in path if s.event=='FIRST_CLOSED_RANGE_CROSS_NOT_QUALIFIED_ENTRY']
            self.assertEqual(len(events),1)
            r=events[0].active;self.assertEqual(r.side,side)
            self.assertLess(r.formed_at,r.first_cross)
            self.assertLessEqual(max(r.upper.confirmed_at,r.lower.confirmed_at),r.formed_at)
            self.assertFalse(module.evidence(events[0])['economic_validation'])

    def test_clock_shift_not_hourly_reseed(self):
        for side in ('long','short'):
            first=states(stream(side));shifted=states(stream(side,7))
            self.assertEqual([s.event for s in first],[s.event for s in shifted])
            for a,b in zip(first,shifted):
                if a.active:
                    self.assertEqual((a.active.upper.price,a.active.lower.price),(b.active.upper.price,b.active.lower.price))
                    self.assertEqual(b.active.formed_at-a.active.formed_at,7*FIVE)

    def test_bounded_restart_and_no_repeated_fresh_cross(self):
        for side in ('long','short'):
            a=states(stream(side));b=states(stream(side),True)
            self.assertEqual(a,b);self.assertTrue(all(len(s.recent)<=5 for s in a))
            self.assertEqual(a[-2].event,'CONTINUING_OLD_RANGE_CROSS')
            self.assertEqual(a[-2].active.setup_id,a[-3].active.setup_id)
            self.assertEqual(a[-1].event,'FAILED_CLOSED_RANGE_CROSS')

    def test_future_duplicate_conflict_gap(self):
        rows=stream();state=states(rows[:4])[-1]
        self.assertIs(module.advance(state,rows[3],as_of_ms=rows[3]['close_time']),state)
        with self.assertRaisesRegex(ValueError,'future'):module.advance(state,rows[4],as_of_ms=rows[3]['close_time'])
        with self.assertRaisesRegex(ValueError,'gap'):module.advance(state,rows[5],as_of_ms=rows[5]['close_time'])
        bad=dict(rows[3],close=100.1)
        with self.assertRaisesRegex(ValueError,'conflict'):module.advance(state,bad,as_of_ms=bad['close_time'])

    def test_postfailure_old_boundaries_cannot_resurrect(self):
        rows=stream();state=states(rows)[-1];old=state.active.setup_id
        for i in range(11,17):
            b=dict(open_time=i*FIVE,close_time=(i+1)*FIVE-1,open=100,high=101,low=99,close=100)
            state=module.advance(state,b,as_of_ms=b['close_time'])
            if state.active.setup_id!=old:
                self.assertGreater(min(state.active.upper.pivot_at,state.active.lower.pivot_at),rows[-1]['close_time'])
        self.assertNotEqual(state.event,'FIRST_CLOSED_RANGE_CROSS_NOT_QUALIFIED_ENTRY')

    def test_no_future_confirmation_or_same_bar_pivot_pair(self):
        path=states(stream()[:5]);self.assertIsNone(path[-1].active)
        rows=[dict(open_time=i*FIVE,close_time=(i+1)*FIVE-1,open=100,high=101,low=99,close=100) for i in range(12)]
        self.assertTrue(all(s.active is None for s in states(rows)))

    def test_checkpoint_contract_and_hash_mismatch(self):
        state=states(stream()[:9])[-1];p=module.checkpoint(state)
        bad=copy.deepcopy(p);bad['state']['active']['upper']['price']=1000
        with self.assertRaisesRegex(ValueError,'checksum'):module.restore(bad,as_of_ms=state.recent[-1].close_time)
        bad=copy.deepcopy(p);bad['schema_version']='legacy';bad['checkpoint_sha256']=module.digest({k:v for k,v in bad.items() if k!='checkpoint_sha256'})
        with self.assertRaisesRegex(ValueError,'contract'):module.restore(bad,as_of_ms=state.recent[-1].close_time)

if __name__=='__main__':unittest.main()
