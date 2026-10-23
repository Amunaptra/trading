import copy
import json
from pathlib import Path
import unittest
from tools.analyze_successor_latest_contexts import analyze


class LatestContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stage=Path('/tmp/successor_impulse_origin_20261010')
        base=stage if stage.exists() else Path(__file__).resolve().parents[1]/'research_lab/reports'
        root=Path('/mnt/SlotEng/Project/trading') if stage.exists() else Path(__file__).resolve().parents[1]
        cls.source=json.loads((base/'successor_latest_six_contexts_20261012_v1.json').read_bytes())
        cls.risk=json.loads((base/'successor_latest_stops_verified_20261012_v1.json').read_bytes())
        cls.policy=json.loads((root/'research_lab/config/cpc_successor_entry_window_v2.json').read_bytes())

    def test_all_six_and_native_identity(self):
        r=analyze(self.source,self.risk,self.policy)
        self.assertEqual(r['denominator'],6);self.assertEqual(r['unknown'],[])
        self.assertEqual(r['native_replay']['comparables'],6)
        self.assertTrue(all(x['current_is_first_closed_cross'] for x in r['rows']))
        self.assertEqual(r['native_replay']['outcomes'],{'stop':2,'tp1':2,'profit_lock':2})

    def test_fresh_loser_and_old_winner_not_conflated(self):
        r=analyze(self.source,self.risk,self.policy)
        apt=next(x for x in r['rows'] if x['symbol']=='APTUSDT')
        ckb=next(x for x in r['rows'] if x['symbol']=='CKBUSDT' and x['side']=='long')
        self.assertEqual(apt['origin']['bars_since_first_cross'],0)
        self.assertEqual(ckb['origin']['bars_since_first_cross'],64)
        self.assertEqual(apt['semantics']['hourly_impulse_age'],9)
        self.assertEqual(ckb['semantics']['hourly_impulse_age'],14)

    def test_future_prefix_not_accepted_as_current_origin(self):
        s=copy.deepcopy(self.source);r=s['rows'][0]
        future=dict(r['causal_pre_bars'][-1],close_time=r['pattern']['signal_close_time']+300000)
        r['causal_pre_bars'].append(future)
        result=analyze(s,self.risk,self.policy)
        self.assertEqual(result['denominator'],6);self.assertEqual(len(result['unknown']),1)

    def test_wrong_risk_owner_censored_not_silently_reused(self):
        r=copy.deepcopy(self.risk);cid=self.source['rows'][0]['candidate']
        owned=next(x for x in r['all_new_versus204'] if x['candidate']==cid)
        owned['symbol']='WRONGUSDT'
        result=analyze(self.source,r,self.policy)
        self.assertEqual(len(result['unknown']),1)
        self.assertEqual(result['unknown'][0]['reason'],'risk_owner_mismatch')


if __name__=='__main__':unittest.main()
