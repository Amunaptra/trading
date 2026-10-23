from copy import deepcopy
import unittest
from research_lab.cpc_successor_v1.context_expectancy_v1 import proposal,trailing_state,FEATURES


def bars(n=80):
    return [dict(close_time=(i+1)*300000-1,close=100+i*.1,high=101+i*.1,low=99+i*.1) for i in range(n)]


class ContextExpectancyTests(unittest.TestCase):
    def test_future_prices_do_not_change_past_features(self):
        a=bars();b=deepcopy(a)
        for row in b[61:]:row.update(close=500,high=501,low=499)
        self.assertEqual(proposal(a,trailing_state(a),60,'long'),proposal(b,trailing_state(b),60,'long'))

    def test_direction_mirror_and_three_completed_stop(self):
        b=bars();s=trailing_state(b);a=proposal(b,s,60,'long');q=proposal(b,s,60,'short')
        self.assertEqual(len(a['features']),len(FEATURES))
        self.assertEqual(a['stop'],min(x['low'] for x in b[58:61]))
        self.assertEqual(q['stop'],max(x['high'] for x in b[58:61]))
        for i in (*range(8),9,11):self.assertAlmostEqual(a['features'][i],-q['features'][i])
        self.assertEqual(a['features'][8],q['features'][8])
        self.assertAlmostEqual(a['target']-a['entry'],2*a['risk'])

    def test_independent_from_crossing_and_barriers(self):
        b=bars();s=trailing_state(b)
        # No native structure, crossing admission, barrier or policy is an input.
        self.assertEqual(proposal(b,s,60,'long')['status'],'PROPOSAL')
        self.assertEqual(proposal(b,s,60,'short')['status'],'PROPOSAL')

    def test_invalid_side_gap_and_no_volatility(self):
        b=bars()
        with self.assertRaises(ValueError):proposal(b,trailing_state(b),60,'neutral')
        b[10]['close_time']+=1
        with self.assertRaisesRegex(ValueError,'gap'):trailing_state(b)
        flat=[dict(close_time=(i+1)*300000-1,close=100,high=100,low=100) for i in range(80)]
        self.assertEqual(proposal(flat,trailing_state(flat),60,'long')['reason'],'zero_atr')


if __name__=='__main__':unittest.main()
