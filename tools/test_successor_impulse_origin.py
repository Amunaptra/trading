import unittest
from dataclasses import replace
from research_lab.cpc_successor_v1.impulse_origin_v3 import create,advance,evidence,pair
from research_lab.cpc_successor_v1.formation_motif_v3 import Turn


def bar(n,c=100,hi=None,lo=None):
    return dict(close_time=(n+1)*300000-1,open=c,close=c,
                high=c+1 if hi is None else hi,low=c-1 if lo is None else lo)


class OriginTests(unittest.TestCase):
    def seeded(self,side='long'):
        s=advance(create('X'),bar(4),as_of_ms=1499999)
        turns=(Turn('HIGH',105,299999,899999),Turn('LOW',95,599999,1199999))
        if side=='short':turns=(Turn('LOW',95,299999,899999),Turn('HIGH',105,599999,1199999))
        return replace(s,turns=turns)

    def test_two_turn_birth_without_four_turn_wait(self):
        s=advance(self.seeded(),bar(5,106),as_of_ms=1799999)
        self.assertIsNotNone(s.long);self.assertEqual(s.long.first_cross,1799999)
        self.assertEqual(evidence(s,'long')['bars_since_first_cross'],0)

    def test_hour_boundary_and_stop_metadata_do_not_reset_identity(self):
        s=advance(self.seeded(),bar(5,106),as_of_ms=1799999);identity=s.long.identity
        for n in range(6,14):
            raw=dict(bar(n,107),stop_price=n,target_price=n,decision_time=n,regime='different')
            s=advance(s,raw,as_of_ms=raw['close_time'])
        self.assertEqual(s.long.identity,identity)
        self.assertEqual(evidence(s,'long')['bars_since_first_cross'],8)

    def test_mirror_short(self):
        s=advance(self.seeded('short'),bar(5,94),as_of_ms=1799999)
        self.assertIsNotNone(s.short);self.assertIsNone(s.long)
        self.assertGreater(evidence(s,'short')['directional_origin_to_close_pct'],0)

    def test_closed_origin_failure_not_resurrected(self):
        s=advance(self.seeded(),bar(5,106),as_of_ms=1799999)
        s=advance(s,bar(6,94),as_of_ms=2099999);failed=s.long
        s=advance(s,bar(7,106),as_of_ms=2399999)
        self.assertEqual(s.long,failed);self.assertEqual(evidence(s,'long')['status'],'FAILED_ORIGIN')

    def test_future_gap_conflict_rejected_and_duplicate_idempotent(self):
        s=self.seeded();self.assertEqual(advance(s,bar(4),as_of_ms=1499999),s)
        for raw,at in ((bar(5),1499999),(bar(6),2099999),(bar(4,101),1499999)):
            with self.assertRaises(ValueError):advance(s,raw,as_of_ms=at)

    def test_no_retroactive_cross(self):
        s=replace(self.seeded(),recent=advance(create('X'),bar(4,106),as_of_ms=1499999).recent)
        s=advance(s,bar(5,107),as_of_ms=1799999)
        self.assertIsNone(s.long)

    def test_pair_clock_not_last_hour_range(self):
        turns=(Turn('HIGH',105,1,3),Turn('LOW',95,2,4))
        self.assertEqual(pair(turns,'long'),(turns[1],turns[0]))
        self.assertIsNone(pair(turns,'short'))

    def test_pivot_confirmation_no_future_turn(self):
        s=create('X');rows=[bar(n,100,hi=105 if n==2 else 101,lo=99) for n in range(5)]
        for r in rows[:4]:s=advance(s,r,as_of_ms=r['close_time'])
        self.assertEqual(s.turns,())
        s=advance(s,rows[4],as_of_ms=rows[4]['close_time'])
        self.assertEqual(len(s.turns),1);self.assertEqual(s.turns[0].confirmed_at,rows[4]['close_time'])


if __name__=='__main__':unittest.main()
