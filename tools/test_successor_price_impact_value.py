import copy
from datetime import datetime,timezone
import unittest
from tools.diagnose_successor_price_impact_value import analyze,attach,fit,key,DAY,label,vector


def clock(month,day=5):
    return int(datetime(2025,month,day,tzinfo=timezone.utc).timestamp()*1000)-1


def sample(month,j,side='long'):
    at=clock(month,5+j)
    return dict(symbol='TESTUSDT',side=side,decision_time=at-300000,signal_close_time=at,
        route='CLOSED_5M_BREAKOUT',reference=100.,stop=99. if side=='long' else 101.,
        capped=dict(r=str(j-1),state='TEST_PRICE_PATH',exit_close_time=at+300000),
        impact_features=dict(quality='OBSERVED_PAST_ONLY_RESPONSE',signed_flow_component_bp=float(j),
            signed_signal_residual_bp=float(j*j+month)))


def cohort():
    return [sample(m,j,s) for m in (4,5,6,7) for j in range(4) for s in ('long','short')]


class ImpactValueTests(unittest.TestCase):
    def test_training_scaling_and_embargo_exclude_prediction_month(self):
        rows=cohort();r=analyze(rows)
        model=next(m for m in r['models'] if m['month']=='2025-06' and m['side']=='long')
        self.assertEqual(model['training_count'],8)
        self.assertLess(model['latest_training_signal'],model['start_ms']-DAY)
        self.assertLess(model['latest_training_label'],model['start_ms'])
        self.assertAlmostEqual(model['model']['means'][0],1.5)
        changed=copy.deepcopy(rows)
        for x in changed:
            if x['signal_close_time']>=clock(6,1):
                x['impact_features']['signed_signal_residual_bp']+=1000
        other=analyze(changed)
        new=next(m for m in other['models'] if m['month']=='2025-06' and m['side']=='long')
        self.assertEqual(model,new)

    def test_future_outcomes_cannot_change_current_predictions(self):
        rows=cohort();a=analyze(rows)
        changed=copy.deepcopy(rows)
        for r in changed:
            if r['signal_close_time']>=clock(7,1):r['capped']['r']='-100'
        b=analyze(changed)
        earlier=lambda v:[r for r in v['predictions'] if r['month']=='2025-06']
        self.assertEqual(earlier(a),earlier(b))
        same_month=lambda v:[r['predicted_stress_bp'] for r in v['predictions'] if r['month']=='2025-07']
        self.assertEqual(same_month(a),same_month(b))

    def test_unknown_target_retained_not_zero_or_suppressed(self):
        rows=cohort();rows[-1]['capped']['r']=None;rows[-1]['capped']['state']='AMBIGUOUS'
        r=analyze(rows)
        p=next(x for x in r['predictions'] if tuple(x['identity'])==key(rows[-1]))
        self.assertIsNone(p['observed_stress_bp'])
        self.assertIsNotNone(p['predicted_stress_bp'])
        self.assertEqual(r['opportunities'],len(rows))

    def test_unknown_feature_and_constant_training_model_unavailable(self):
        self.assertIsNone(vector(dict(impact_features=dict(quality='UNKNOWN'))))
        rows=[sample(4,j) for j in range(4)]
        for r in rows:r['impact_features']['signed_flow_component_bp']=0.
        self.assertIsNone(fit(rows))

    def test_cost_label_and_past_mean_benchmark(self):
        row=sample(4,3)
        self.assertEqual(label(row),190.)
        r=analyze(cohort())
        m=next(x for x in r['models'] if x['month']=='2025-06' and x['side']=='long')
        self.assertEqual(m['benchmark_stress_bp'],40.)
        for g in r['groups']:
            if g['comparable_count']:self.assertIsNotNone(g['model_mse'])

    def test_identity_route_clock_and_nonfinite_rejections(self):
        row=sample(4,0);impact=dict(row,features=dict(quality='OBSERVED_PAST_ONLY_RESPONSE',
            signal_close=row['signal_close_time'],fit_last_return_close=row['signal_close_time']-300000))
        self.assertEqual(len(attach([row],[impact],1)),1)
        for field in ('route','signal_close_time'):
            bad=copy.deepcopy(impact);bad[field]='bad'
            with self.assertRaises(ValueError):attach([row],[bad],1)
        bad=copy.deepcopy(row);bad['impact_features']['signed_flow_component_bp']=float('inf')
        with self.assertRaises(ValueError):vector(bad)
        bad=copy.deepcopy(row);bad['capped']['exit_close_time']=row['signal_close_time']+DAY+1
        with self.assertRaisesRegex(ValueError,'label_clock'):analyze([bad])
        with self.assertRaisesRegex(ValueError,'duplicate'):analyze([row,row])


if __name__=='__main__':unittest.main()
