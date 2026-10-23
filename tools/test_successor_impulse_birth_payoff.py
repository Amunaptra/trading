import unittest
from tools.analyze_successor_impulse_birth_payoff import birth_plan
from tools.analyze_successor_motif_payoff import follow
from research_lab.cpc_successor_v1.impulse_origin_v3 import Leg
from research_lab.cpc_successor_v1.formation_motif_v3 import Turn
from tools.test_successor_impulse_origin import bar


class PayoffTests(unittest.TestCase):
    def fixture(self,side='long'):
        history=[dict(bar(n,100),open_time=n*300000,received_at_ms=(n+1)*300000,
                      receipt_origin='LIVE_WS_CLOSED_EVENT') for n in range(3)]
        leg=Leg('id',side,Turn('LOW' if side=='long' else 'HIGH',95 if side=='long' else 105,299999,599999),
                Turn('HIGH' if side=='long' else 'LOW',101 if side=='long' else 99,299999,599999),899999,100)
        return leg,history

    def test_original_control_risk_mirrored(self):
        for side,stop,target in (('long','99','102'),('short','101','98')):
            leg,history=self.fixture(side);p=birth_plan(leg,history,2)
            self.assertEqual(p['stop'],stop);self.assertEqual(p['target'],target)

    def test_no_future_stop_prices(self):
        leg,history=self.fixture();p=birth_plan(leg,history,2)
        history.append(dict(history[-1],low=1,high=1000))
        self.assertEqual(p,birth_plan(leg,history,2))

    def test_incomplete_path_not_success(self):
        leg,history=self.fixture();p=birth_plan(leg,history,2)
        self.assertEqual(follow(p,[])['state'],'RIGHT_CENSORED')

    def test_same_bar_both_not_assumed_win(self):
        leg,history=self.fixture();p=birth_plan(leg,history,2)
        nxt=dict(bar(3,100,hi=103,lo=98),open_time=900000)
        self.assertEqual(follow(p,[nxt])['state'],'SAME_BAR_BOTH_AMBIGUOUS')


if __name__=='__main__':unittest.main()
