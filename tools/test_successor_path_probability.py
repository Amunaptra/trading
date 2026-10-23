import copy
from datetime import datetime,timezone
import unittest
import numpy as np
from tools.diagnose_successor_path_probability import fit,predict,analyze,DAY,CLASSES


def fixture():
    rows=[]
    for month in (3,4,5):
        start=int(datetime(2025,month,5,tzinfo=timezone.utc).timestamp()*1000)
        for j in range(18):
            clock=start+j*300000;state=CLASSES[j%3]
            rows.append(dict(symbol='BTCUSDT',side='long',signal_close_time=clock,decision_time=clock-3600000,
                reference=100,stop=99,target=102,route='CLOSED_5M_BREAKOUT',
                flow_features=dict(previous12_quote_balance=str((j-9)/20),signal_quote_balance=str((j%3-1)/2)),
                impact_features=dict(quality='OBSERVED_PAST_ONLY_RESPONSE',signal_close=clock,
                    fit_last_return_close=clock-300000,signed_flow_component_bp=j-9,signed_signal_residual_bp=j%3),
                capped=dict(state=state,r='2' if state=='TARGET_FIRST' else '-1' if state=='STOP_FIRST' else '.2',
                    exit_close_time=clock+DAY)))
    return rows


class PathProbabilityTests(unittest.TestCase):
    def test_probabilities_finite_normalized_and_class_separation(self):
        x=[[float(j%3-1),float(j%5),0.,0.,0.,10.] for j in range(90)]
        model=fit(x,[j%3 for j in range(90)])
        self.assertTrue(model['converged'])
        for k in range(3):
            p=predict(model,[float(k-1),2.,0.,0.,0.,10.])
            self.assertAlmostEqual(sum(p),1.)
            self.assertEqual(k,int(np.argmax(p)))

    def test_missing_training_class_and_constant_features_finite(self):
        model=fit([[0.]*6 for _ in range(12)],[1]*12)
        self.assertTrue(model['converged'])
        p=predict(model,[0.]*6)
        self.assertTrue(all(0<v<1 for v in p))
        self.assertGreater(p[1],p[0])

    def test_training_clocks_precede_prediction_and_no_future_label_leakage(self):
        rows=fixture();a=analyze(rows)
        changed=copy.deepcopy(rows)
        for r in changed:
            if datetime.fromtimestamp(r['signal_close_time']/1000,timezone.utc).month==5:
                r['capped'].update(state='STOP_FIRST',r='-1')
        b=analyze(changed)
        pa=[p['probabilities'] for p in a['predictions'] if p['month']=='2025-05']
        pb=[p['probabilities'] for p in b['predictions'] if p['month']=='2025-05']
        self.assertEqual(pa,pb)
        for m in a['models']:
            start=int(datetime.fromisoformat(m['month']+'-01').replace(tzinfo=timezone.utc).timestamp()*1000)
            if m['latest_training_signal'] is not None:self.assertLessEqual(m['latest_training_signal'],start-DAY)
            if m['latest_training_label'] is not None:self.assertLess(m['latest_training_label'],start)

    def test_unknown_kept_not_imputed(self):
        rows=fixture();rows[-1]['capped'].update(state='SAME_BAR_BOTH_AMBIGUOUS',r=None,exit_close_time=None)
        result=analyze(rows)
        self.assertEqual(len(rows),len(result['predictions']))
        p=result['predictions'][-1]
        self.assertIsNone(p['class_index']);self.assertIsNone(p['observed_stress_bp'])

    def test_no_horizon_training_means_no_payoff_forecast(self):
        rows=[r for r in fixture() if r['capped']['state']!='HORIZON_MARK']
        result=analyze(rows)
        current=[p for p in result['predictions'] if p['month']=='2025-05']
        self.assertTrue(all(p['probabilities'] is not None for p in current))
        self.assertTrue(all(p['predicted_stress_bp'] is None for p in current))

    def test_future_features_invalid_numeric_and_duplicates_fail(self):
        for kind in ('future','nan','duplicate'):
            rows=fixture()
            if kind=='future':rows[0]['impact_features']['fit_last_return_close']=rows[0]['signal_close_time']
            elif kind=='nan':rows[0]['flow_features']['signal_quote_balance']='NaN'
            else:rows.append(copy.deepcopy(rows[0]))
            with self.assertRaises(ValueError):analyze(rows)


if __name__=='__main__':unittest.main()
