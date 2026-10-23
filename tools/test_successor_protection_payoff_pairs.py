import unittest
from tools.analyze_successor_protection_payoff_pairs import measure,analyze


class PairTests(unittest.TestCase):
    def setUp(self):
        self.m=dict(candidate='a',symbol='X',side='long',outcome='profit_lock',
                    bars=[dict(open_time=600000,open='101')])
        common={k:self.m[k] for k in ('candidate','symbol','side','outcome')}
        self.p=dict(common,state='TARGET_FIRST',horizon_minutes=120,touch_open_ms=600000,touch_after_actual_exit=True)
        self.g=dict(common,filled_entry='100',raw_stop='90',emitted_stop='91',emitted_target='118',gross_exit_r='.5')

    def test_actual_reward_not_fixed_2r(self):
        r=measure(self.m,self.p,self.g)
        self.assertEqual(r['initial_hold_ideal_r'],'1.8')
        self.assertEqual(r['paired_delta_r'],'1.3')

    def test_saved_profit_against_later_initial_stop(self):
        self.p['state']='STOP_FIRST'
        self.assertEqual(measure(self.m,self.p,self.g)['paired_delta_r'],'-1.4')

    def test_gap_no_fabricated_fill(self):
        self.m['bars'][0]['open']='120'
        self.assertIsNone(measure(self.m,self.p,self.g)['paired_delta_r'])

    def test_unknown_owner_retained(self):
        x=analyze({'rows':[self.m]},{'rows':[]},{'rows':[]})
        self.assertEqual(x['source_denominator'],1)
        self.assertEqual(x['rows'][0]['state'],'UNKNOWN_ORIGINAL_PROTECTION_OWNER')

    def test_no_touch_not_zero_payoff(self):
        self.p['state']='NO_TOUCH'
        self.assertIsNone(measure(self.m,self.p,self.g)['initial_hold_ideal_r'])

    def test_identity_and_horizon_conflict(self):
        self.p['symbol']='OTHER'
        with self.assertRaises(ValueError):measure(self.m,self.p,self.g)
        self.p['symbol']='X';self.p['horizon_minutes']=60
        with self.assertRaises(ValueError):measure(self.m,self.p,self.g)

    def test_short_mirror(self):
        for x in (self.m,self.p,self.g):x['side']='short'
        self.g.update(raw_stop='110',emitted_stop='109',emitted_target='82')
        self.m['bars'][0]['open']='99'
        self.assertEqual(measure(self.m,self.p,self.g)['initial_hold_ideal_r'],'1.8')


if __name__=='__main__':unittest.main()
