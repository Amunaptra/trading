from decimal import Decimal as D
import copy
import unittest
from tools.analyze_successor_price_impact import features,regress,FIVE


def fixture():
    bars=[];price=D('100')
    for i in range(64):
        price*=D('1.0001') if i%2 else D('1.0003')
        q=D(100+i)
        bars.append(dict(close_time=(i+1)*FIVE-1,close=price,quote_volume=q,
                         taker_buy_quote_volume=q*D('0.6') if i%2 else q*D('0.4')))
    return bars,dict(side='long',signal_close_time=bars[61]['close_time'],reference=float(bars[61]['close']))


class PriceImpactTests(unittest.TestCase):
    def test_exact_linear_relation_and_zero_current_flow(self):
        x=list(range(60));y=[2+3*t for t in x]
        r=regress(x,y,0,5,1)
        self.assertAlmostEqual(r['slope_bp'],3)
        self.assertAlmostEqual(r['intercept_bp'],2)
        self.assertAlmostEqual(r['signed_signal_residual_bp'],3)

    def test_fit_excludes_signal_and_future(self):
        bars,c=fixture();a=features(c,bars,61)
        changed=copy.deepcopy(bars);changed[62]['close']=D(999)
        self.assertEqual(a,features(c,changed,61))
        changed[61]['close']=D(102);c['reference']=102
        b=features(c,changed,61)
        for key in ('slope_bp','intercept_bp','quote_volume_scale','historical_r2'):
            self.assertEqual(a[key],b[key])
        self.assertLess(a['fit_last_return_close'],a['signal_close'])
        self.assertEqual(len(a['replay_inputs']['x_history']),60)

    def test_side_mirrors_residual_not_fit(self):
        bars,c=fixture();a=features(c,bars,61);c['side']='short';b=features(c,bars,61)
        self.assertEqual(a['slope_bp'],b['slope_bp'])
        self.assertEqual(a['signed_signal_residual_bp'],-b['signed_signal_residual_bp'])

    def test_replay_and_volume_scale_invariance(self):
        bars,c=fixture();a=features(c,bars,61);x=a['replay_inputs']
        r=regress(x['x_history'],x['return_history_bp'],x['signal_x'],x['signal_return_bp'],x['sign'])
        self.assertTrue(all(a[k]==v for k,v in r.items()))
        for b in bars:
            for key in ('quote_volume','taker_buy_quote_volume'):b[key]*=D(100)
        b=features(c,bars,61)
        self.assertAlmostEqual(a['signed_signal_residual_bp'],b['signed_signal_residual_bp'])

    def test_zero_history_variance_gap_and_reference_rejected(self):
        with self.assertRaisesRegex(ValueError,'NO_VARIATION'):regress([0]*60,[1]*60,0,1,1)
        bars,c=fixture();bars[10]['close_time']+=1
        with self.assertRaisesRegex(ValueError,'history_gap'):features(c,bars,61)
        bars,c=fixture();c['reference']=999
        with self.assertRaisesRegex(ValueError,'reference'):features(c,bars,61)


if __name__=='__main__':unittest.main()
