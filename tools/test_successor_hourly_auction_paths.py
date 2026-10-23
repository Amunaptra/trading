from decimal import Decimal as D
import unittest
from tools.analyze_successor_hourly_auction_cohort import evaluate,touch,DAY,MINUTE,summary,collect,hours
from tools.test_successor_hourly_failed_auction import bar,seed
from research_lab.cpc_successor_v1.hourly_failed_auction_v1 import advance


def plan():
    state=seed();a=bar(14,112,114,111)
    state=advance(state,a,as_of_ms=a['close_time']).state
    b=bar(15,109,113,107)
    return advance(state,b,as_of_ms=b['close_time']).observation


def minute(p,offset,o=109,h=110,l=108,c=109):
    at=p['source_returned_at']+offset*MINUTE
    return dict(open_time=at-MINUTE+1,close_time=at,open=D(o),high=D(h),low=D(l),close=D(c))


class PathTests(unittest.TestCase):
    def test_return_minute_wick_not_stop(self):
        p=plan();stream=[minute(p,0,h=120,l=100),minute(p,1,h=110,l=104,c=105)]
        paths,_=evaluate([p],stream)
        self.assertEqual(paths[p['observation_id']]['state'],'TARGET_FIRST')

    def test_both_barriers_unknown(self):
        p=plan();r=touch(p,minute(p,1,h=115,l=104))
        self.assertEqual(r['state'],'SAME_MINUTE_BOTH_UNKNOWN');self.assertIsNone(r['gross_bp'])

    def test_gap_unknown(self):
        p=plan();self.assertEqual(touch(p,minute(p,1,o=115,h=116,l=114))['state'],'OPEN_GAP_UNKNOWN')

    def test_original_target_not_2r(self):
        p=plan();r=touch(p,minute(p,1,h=110,l=104))
        self.assertEqual(D(r['gross_r']),D('.8'))
        self.assertEqual(D(r['stress_bp']),D(r['gross_bp'])-10)

    def test_stop_and_horizon_mark(self):
        p=plan();self.assertEqual(touch(p,minute(p,1,h=115,l=108))['state'],'STOP_FIRST')
        self.assertEqual(touch(p,minute(p,1440,c=108))['state'],'HORIZON_MARK')

    def test_right_censor_and_missing_entry_clock(self):
        p=plan();paths,_=evaluate([p],[minute(p,0)])
        self.assertEqual(paths[p['observation_id']]['state'],'RIGHT_CENSORED')
        with self.assertRaises(ValueError):evaluate([p],[minute(p,1)])

    def test_gap_duplicate_observation_and_authority(self):
        p=plan()
        with self.assertRaises(ValueError):evaluate([p],[minute(p,0),minute(p,2)])
        with self.assertRaises(ValueError):evaluate([p,p],[minute(p,0)])
        with self.assertRaises(ValueError):evaluate([dict(p,executable=True)],[minute(p,0)])

    def test_whole_source_and_nonreturn_preserved(self):
        source=collect('TESTUSDT',[bar(i) for i in range(14)]+[bar(14,112,114,111)])
        self.assertEqual(source['candidate_count'],1)
        self.assertEqual(source['records'][0]['status'],'ESCAPED_RETURN_RIGHT_CENSORED')
        self.assertFalse(source['observations'])

    def test_unknown_kept_in_summary_denominator(self):
        p=plan();paths,_=evaluate([p],[minute(p,0)])
        out=summary([], [p], paths)['groups']['ALL']
        self.assertEqual((out['observations'],out['known_paths'],out['unknown_paths']),(1,0,1))
        self.assertIsNone(out['mean_stress_bp'])

    def test_hour_aggregation_strict_grid(self):
        p=plan();end=p['source_returned_at']
        stream=[minute(p,-59+i) for i in range(60)]
        h=list(hours(stream))[0]
        self.assertEqual(h['close_time'],end)
        with self.assertRaises(ValueError):list(hours(stream[:-1]))
        bad=[dict(b,open_time=b['open_time']+1) for b in stream]
        with self.assertRaises(ValueError):list(hours(bad))


if __name__=='__main__':unittest.main()
