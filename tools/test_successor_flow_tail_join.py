import unittest
from decimal import Decimal as D
from tools.analyze_successor_flow_tail_join import sign,summarize,join,analyze


class JoinTest(unittest.TestCase):
    def test_physical_sign_and_missing(self):
        self.assertEqual([sign(v) for v in ('0.1','-0.1','0',None)],['POSITIVE','NEGATIVE','ZERO','UNDEFINED'])
        for v in ('NaN','2'):
            with self.assertRaises(ValueError):sign(v)

    def test_common_pair_keeps_unknown(self):
        rows=[dict(reference=100,stop=90,capped=dict(state='HORIZON_MARK',r='0.2'),uncapped=dict(state='HORIZON_MARK',r='0.2')),
              dict(capped=dict(state='SAME_BAR_BOTH_AMBIGUOUS',r=None),uncapped=dict(state='STOP_FIRST',r='-1'))]
        r=summarize(rows);self.assertEqual(r['denominator'],2);self.assertEqual(r['common_known'],1)
        self.assertEqual(D(r['uncapped']['mean_gross_basis_points']),D('200'))

    def test_small_risk_units(self):
        r=summarize([dict(reference=100,stop=99.99,capped=dict(state='TARGET_FIRST',r='2'),uncapped=dict(state='HORIZON_MARK',r='100'))])
        self.assertEqual(D(r['uncapped']['mean_gross_basis_points']),D('100'))

    def test_rejects_partial_population(self):
        with self.assertRaises(ValueError):join([],[])

    def population(self):
        flow=[];tail=[]
        for i in range(6401):
            r=dict(symbol='X',side='long',decision_time=i,signal_close_time=i,
                   route='CLOSED_5M_BREAKOUT',reference=100,stop=90,target=120,
                   paths={'1440':'STOP_FIRST'},frozen_level=99)
            features={p+'_'+u+'_balance':'0.1' for p in ('signal','previous12') for u in ('base','quote')}
            flow.append(dict(r,first_eligible_per_hour_side=True,features=features))
            tail.append(dict(r,capped=dict(state='STOP_FIRST',r='-1'),uncapped=dict(state='STOP_FIRST',r='-1')))
        return flow,tail

    def test_exact_geometry_and_duplicate_proof(self):
        f,t=self.population();self.assertEqual(len(join(f,t)),6401)
        t[0]['target']=121
        with self.assertRaises(ValueError):join(f,t)
        f,t=self.population();t[1]=t[0]
        with self.assertRaises(ValueError):join(f,t)

    def test_partition_conservation(self):
        f,t=self.population();rows=join(f,t);g=analyze(rows)
        for unit in ('base','quote'):
            self.assertEqual(sum(x['denominator'] for x in g if x['scope']=='overall' and x['unit']==unit),6401)


if __name__=='__main__':unittest.main()
