import unittest
from dataclasses import replace
from research_lab.cpc_successor_v1 import formation_motif_v3 as m


class FormationTests(unittest.TestCase):
    def bars(self):
        closes=[100,100.5,101.2,102,101.3,100.2,99.2,98,99.2,100,101,101.5,100.6,99.7,99,98.5,99.4,100.2]
        return [dict(close_time=(i+1)*m.FIVE-1,open=c,high=c+.2,low=c-.2,close=c) for i,c in enumerate(closes)]

    def replay(self,bars):
        s=m.create('TEST')
        for b in bars:s=m.advance(s,b,as_of_ms=b['close_time'])
        return s

    def next_bar(self,s,close):
        return dict(close_time=s.recent[-1].close_time+m.FIVE,open=close,high=close+.1,low=close-.1,close=close)

    def test_four_turns_known_only_after_two_right_bars(self):
        bars=self.bars()
        self.assertIsNone(self.replay(bars[:-1]).active)
        s=self.replay(bars)
        self.assertEqual(s.active.archetype,'CONVERGING')
        self.assertEqual(s.active.formed_at,bars[-1]['close_time'])
        self.assertIsNone(s.active.first_cross)
        self.assertTrue(all(t.confirmed_at==t.pivot_at+2*m.FIVE for t in s.active.turns))

    def test_all_archetypes_kept_not_a_winning_shape_filter(self):
        for hi,lo,label in ((11,1,'BALANCED'),(10,2,'CONVERGING'),(12,0,'EXPANDING'),(12,2,'UPWARD_STAIRS'),(10,0,'DOWNWARD_STAIRS')):
            turns=(m.Turn('HIGH',11,0,2),m.Turn('LOW',1,3,5),m.Turn('HIGH',hi,6,8),m.Turn('LOW',lo,9,11))
            self.assertEqual(m.archetype(turns),label)

    def test_both_directions_continue_without_new_hour_identity(self):
        for side,close in (('long',103),('short',97)):
            s=self.replay(self.bars());sid=s.active.setup_id
            for _ in range(15):
                b=self.next_bar(s,close);s=m.advance(s,b,as_of_ms=b['close_time'])
                self.assertEqual(s.active.setup_id,sid)
            self.assertEqual(s.active.side,side)
            self.assertEqual(s.event,'CONTINUING_OLD_FORMATION_CROSS')

    def test_failed_attempt_cannot_resurrect(self):
        s=self.replay(self.bars())
        for close in (103,100,103):
            b=self.next_bar(s,close);s=m.advance(s,b,as_of_ms=b['close_time'])
        self.assertIsNotNone(s.active.failed_at)
        self.assertEqual(s.event,'FAILED_ATTEMPT_NOT_RESURRECTED')

    def test_risk_regime_context_and_future_labels_cannot_change_formation(self):
        bars=self.bars();a=self.replay(bars)
        b=self.replay([dict(r,risk_distance=1000,regime_confidence=0,context_close=0,outcome='stop') for r in bars])
        self.assertEqual(a,b)

    def test_duplicate_conflict_gap_and_future(self):
        s=self.replay(self.bars());last=self.bars()[-1]
        self.assertIs(m.advance(s,last,as_of_ms=last['close_time']),s)
        for raw,at,error in ((dict(last,close=last['close']+.01),last['close_time'],'conflict'),
                (dict(last,close_time=last['close_time']+2*m.FIVE),last['close_time']+2*m.FIVE,'gap'),
                (self.next_bar(s,100),last['close_time'],'future'),
                (dict(self.next_bar(s,100),closed=False),last['close_time']+m.FIVE,'unclosed')):
            with self.assertRaisesRegex(ValueError,error):m.advance(s,raw,as_of_ms=at)

    def test_dual_extremum_does_not_fabricate_turn_order(self):
        bars=[dict(close_time=(i+1)*m.FIVE-1,open=100,close=100,high=110 if i==2 else 101,low=90 if i==2 else 99) for i in range(5)]
        s=self.replay(bars)
        self.assertEqual(s.event,'AMBIGUOUS_TURN_ORDER');self.assertEqual(s.turns,())

    def test_plateau_not_guessed_and_same_kind_only_extreme_replaces(self):
        bars=[dict(close_time=(i+1)*m.FIVE-1,open=100,close=100,high=101,low=99) for i in range(8)]
        self.assertEqual(self.replay(bars).turns,())
        a=m.Turn('HIGH',10,0,2)
        self.assertEqual(m.append_turn((a,),m.Turn('HIGH',9,5,7)),(a,))
        b=m.Turn('HIGH',11,5,7);self.assertEqual(m.append_turn((a,),b),(b,))

    def test_no_order_authority_or_price_target_in_observer(self):
        e=m.evidence(self.replay(self.bars()))
        self.assertFalse(e['eligible_for_execution']);self.assertFalse(e['economic_validation'])
        self.assertNotIn('stop_price',e);self.assertNotIn('target_price',e)

    def test_preformation_plateau_breach_is_not_a_fresh_unbroken_base(self):
        bars=self.bars()[:14]
        for c in (104,104,104,100,99.6,99,98.5,99.5,100.1):
            bars.append(dict(close_time=(len(bars)+1)*m.FIVE-1,open=c,high=c+.2,low=c-.2,close=c))
        s=self.replay(bars)
        self.assertIsNone(s.active)
        self.assertEqual(s.event,'FORMING_BOUNDARY_ALREADY_CLOSED_BREACHED')

    def test_child_requires_four_separate_post_failure_turns(self):
        s=self.replay(self.bars());parent=s.active.setup_id
        for c in (103,100):
            b=self.next_bar(s,c);s=m.advance(s,b,as_of_ms=b['close_time'])
        failure=s.active.failed_at
        for source in self.bars():
            b=dict(source,close_time=s.recent[-1].close_time+m.FIVE)
            s=m.advance(s,b,as_of_ms=b['close_time'])
        self.assertNotEqual(s.active.setup_id,parent)
        self.assertEqual(s.active.parent_id,parent)
        self.assertTrue(all(t.pivot_at>failure for t in s.active.turns))
        self.assertIsNone(s.active.first_cross)

    def test_price_scale_does_not_change_phase_or_shape(self):
        a=self.replay(self.bars())
        b=self.replay([dict(r,**{k:10*r[k] for k in ('open','high','low','close')}) for r in self.bars()])
        self.assertEqual(a.event,b.event);self.assertEqual(a.active.archetype,b.active.archetype)

    def test_bounded_history_is_unknown_not_an_invented_base(self):
        s=self.replay(self.bars()[:14])
        for _ in range(300):
            b=dict(s.recent[-1].__dict__,close_time=s.recent[-1].close_time+m.FIVE)
            s=m.advance(s,b,as_of_ms=b['close_time'])
        for c in [98.5,99,100]:
            b=self.next_bar(s,c);s=m.advance(s,b,as_of_ms=b['close_time'])
        self.assertEqual(len(s.recent),256)
        self.assertIsNone(s.active)
        self.assertEqual(s.event,'UNKNOWN_FORMATION_HISTORY_NOT_RETAINED')


if __name__=='__main__':unittest.main()
