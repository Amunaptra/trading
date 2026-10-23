from dataclasses import replace
import unittest
from tools.probe_successor_inner_recovery import seal,advance,derive,FIVE
from research_lab.cpc_successor_v1.formation_motif_v3 import make_formation


def fixture(side='long'):
    # Extrema separated beyond each strict five-bar window. H0,L0,H1,L2,H3,L4.
    close=[100,101,104,101,98,94,98,103,110,107,104,100,102,105,107,105,104,102,103,104]
    if side=='short':close=[220-v for v in close]
    return [dict(open_time=i*FIVE,close_time=(i+1)*FIVE-1,open=v,close=v,high=v+.2,low=v-.2,closed=True)
            for i,v in enumerate(close)]


def next_bar(event,close,low=None,high=None):
    at=event.last_bar.close_time+1
    return dict(open_time=at,close_time=at+FIVE-1,open=close,close=close,
                low=close-.1 if low is None else low,high=close+.1 if high is None else high,closed=True)


class InnerRecoveryTests(unittest.TestCase):
    def event(self,side='long'):
        rows=fixture(side);result=seal('TESTUSDT',side,rows,as_of_ms=rows[-1]['close_time'])
        self.assertEqual('EVENT_IDENTITY_OBSERVED_NOT_QUALIFIED',result['status'])
        return result['event']

    def test_birth_at_confirmation_not_pivot_and_short_mirror(self):
        for side in ('long','short'):
            e=self.event(side)
            self.assertEqual(e.turns[-1].pivot_at+2*FIVE,e.born_at)
            self.assertEqual('PENDING_INNER_RECOVERY',e.phase)
            self.assertEqual(6,len(e.turns))
        long=self.event();short=self.event('short')
        self.assertAlmostEqual(long.target,220-short.target)
        self.assertAlmostEqual(long.stop,220-short.stop)

    def test_not_equivalent_to_old_outer_motif(self):
        e=self.event();old=make_formation(e.symbol,e.turns[-4:],e.born_at)
        row=next_bar(e,108);new=advance(e,row,as_of_ms=row['close_time'])
        self.assertEqual('FIRST_INNER_RECLAIM_OBSERVED_NOT_ENTRY_AUTHORITY',new.phase)
        self.assertLess(row['close'],old.upper)
        self.assertGreater(row['close'],e.inner)
        self.assertEqual(e.event_id,new.event_id)
        self.assertEqual(e.target,new.target)
        self.assertNotEqual(2*(row['close']-e.stop),e.target-row['close'])

    def test_stop_priority_not_inferred_same_bar_order(self):
        e=self.event()
        for low,high,phase in ((101,109,'PRE_TRIGGER_STOP_INVALIDATED'),
                              (103,111,'PRE_TRIGGER_TARGET_REVISITED'),
                              (101,111,'PRE_TRIGGER_BOTH_BOUNDARIES_UNKNOWN_ORDER')):
            row=next_bar(e,108,low,high);r=advance(e,row,as_of_ms=row['close_time'])
            self.assertEqual(phase,r.phase);self.assertIsNone(r.trigger_at)
            later=next_bar(r,108);again=advance(r,later,as_of_ms=later['close_time'])
            self.assertEqual(phase,again.phase)

    def test_no_backdated_trigger_or_target(self):
        for price,phase in ((108,'ALREADY_CROSSED_BY_CONFIRMATION'),(111,'TARGET_ALREADY_REVISITED')):
            rows=fixture();rows[-1].update(open=price,close=price,high=price+.2,low=price-.2)
            e=seal('TESTUSDT','long',rows,as_of_ms=rows[-1]['close_time'])['event']
            self.assertIsNotNone(e);self.assertEqual(phase,e.phase);self.assertIsNone(e.trigger_at)

    def test_invalid_prefix_mutated_geometry_and_unknown_ancestry(self):
        rows=fixture()
        self.assertIsNone(seal('TESTUSDT','long',rows[-5:],as_of_ms=rows[-1]['close_time'])['event'])
        for bad in (rows+rows[-1:],rows[:5]+rows[6:]):
            with self.assertRaises(ValueError):derive(bad,bad[-1]['close_time'])
        with self.assertRaises(ValueError):derive(rows,rows[-1]['close_time']-1)
        e=self.event();row=next_bar(e,108)
        with self.assertRaises(ValueError):advance(replace(e,target=e.target+1),row,as_of_ms=row['close_time'])

    def test_prefix_causality_and_duplicate_idempotence(self):
        rows=fixture();e=self.event();before=seal('TESTUSDT','long',rows[:-1],as_of_ms=rows[-2]['close_time'])
        self.assertIsNone(before['event'])
        self.assertEqual(e,advance(e,rows[-1],as_of_ms=rows[-1]['close_time']))
        row=next_bar(e,108);r=advance(e,row,as_of_ms=row['close_time'])
        self.assertEqual(e.inner,r.inner);self.assertEqual(e.stop,r.stop);self.assertEqual(e.target,r.target)


if __name__=='__main__':unittest.main()
