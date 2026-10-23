from copy import deepcopy
import json
from pathlib import Path
import unittest
from tools.analyze_successor_fresh_contexts import analyze


class FreshContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stage=Path('/tmp/successor_impulse_origin_20261010');base=stage if stage.exists() else Path(__file__).resolve().parents[1]/'research_lab/reports'
        root=Path('/mnt/SlotEng/Project/trading') if stage.exists() else Path(__file__).resolve().parents[1]
        cls.source=json.loads((base/'successor_fresh_six_contexts_20261012_v1.json').read_bytes())
        cls.risk=json.loads((base/'successor_fresh_closure_attribution_20261012_v2.json').read_bytes())
        cls.policy=json.loads((root/'research_lab/config/cpc_successor_entry_window_v2.json').read_bytes())

    def test_all_six_same_native_decision(self):
        r=analyze(self.source,self.risk,self.policy)
        self.assertEqual((r['denominator'],r['unknown']),(6,[]))
        self.assertEqual(r['native_replay']['comparables'],6)
        self.assertEqual(r['native_replay']['outcomes'],{'stop':3,'profit_lock':3})

    def test_fresh_stop_and_old_winners_retained(self):
        r=analyze(self.source,self.risk,self.policy);by={x['symbol']:x for x in r['rows']}
        self.assertEqual(by['LSKUSDT']['origin']['bars_since_first_cross'],0)
        self.assertEqual(by['PLUMEUSDT']['origin']['bars_since_first_cross'],0)
        self.assertEqual(by['BATUSDT']['origin']['bars_since_first_cross'],58)
        self.assertEqual(by['LSKUSDT']['outcome'],'stop')
        self.assertEqual(by['PLUMEUSDT']['outcome'],'profit_lock')

    def test_wrong_owner_or_cohort_not_reused(self):
        risk=deepcopy(self.risk);risk['rows'][0]['symbol']='WRONG'
        self.assertEqual(len(analyze(self.source,risk,self.policy)['unknown']),1)
        s=deepcopy(self.source);s['rows'][0]['cohort']='NEW_SIX_AFTER206'
        self.assertEqual(len(analyze(s,self.risk,self.policy)['unknown']),1)

    def test_future_price_or_wrong_policy_rejected(self):
        s=deepcopy(self.source);r=s['rows'][0]
        r['causal_pre_bars'].append(dict(r['causal_pre_bars'][-1],close_time=r['pattern']['signal_close_time']+300000))
        self.assertEqual(len(analyze(s,self.risk,self.policy)['unknown']),1)
        p=deepcopy(self.policy);p['gross_target_r']=3
        with self.assertRaisesRegex(ValueError,'policy'):analyze(self.source,self.risk,p)


if __name__=='__main__':unittest.main()
