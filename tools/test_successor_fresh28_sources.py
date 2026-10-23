from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import unittest
from tools.analyze_successor_fresh28_sources import analyze


class Original28Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base=Path(__file__).resolve().parents[1]
        folder=Path(os.environ.get('SUCCESSOR_FRESH28_FIXTURES',str(base/'research_lab/reports')))
        old=Path(os.environ.get('SUCCESSOR_FRESH28_SNAPSHOT_DIR',str(folder)))
        cls.s=json.loads((folder/'successor_fresh28_sources_20261016_complete_v1.json').read_bytes())
        cls.snap=json.loads((old/'successor_current_loss_delta_20261016T1350_v1.json').read_bytes())
        cls.r=json.loads((folder/'successor_fresh_closure_attribution_20261016T1350_v2.json').read_bytes())
        cls.policy=json.loads(Path(os.environ.get('SUCCESSOR_ENTRY_POLICY',str(base/'research_lab/config/cpc_successor_entry_window_v2.json'))).read_bytes())

    def test_all_outcomes_original_contracts_exact(self):
        result=analyze(self.s,self.snap,self.r,self.policy)
        self.assertEqual(result['count'],28)
        self.assertEqual(result['original_input_receipts_checked'],672)
        self.assertEqual({k:v['n'] for k,v in result['groups'].items()},{'stop':16,'profit_lock':7,'tp1':5})

    def test_no_cohort_member_can_disappear(self):
        source=deepcopy(self.s);source['rows'].pop()
        with self.assertRaisesRegex(ValueError,'complete28_source_required'):
            analyze(source,self.snap,self.r,self.policy)

    def test_duplicate_cannot_replace_missing_member(self):
        source=deepcopy(self.s);source['rows'][-1]=deepcopy(source['rows'][0])
        with self.assertRaisesRegex(ValueError,'whole28_membership'):
            analyze(source,self.snap,self.r,self.policy)

    def test_owner_geometry_mismatch_rejected(self):
        snapshot=deepcopy(self.snap);cid=self.s['rows'][0]['candidate']
        snapshot['new_owners'][cid]['intent']['source_plan']['tp1']='999'
        with self.assertRaisesRegex(ValueError,'intent_geometry_changed'):
            analyze(self.s,snapshot,self.r,self.policy)

    def test_expired_submission_cannot_become_valid(self):
        snapshot=deepcopy(self.snap);cid=self.s['rows'][0]['candidate'];o=snapshot['new_owners'][cid]
        o['submitted_at_ms']=o['intent']['successor_signal_plan']['expires_at_ms']+1
        with self.assertRaisesRegex(ValueError,'original_submission_window'):
            analyze(self.s,snapshot,self.r,self.policy)

    def test_wrong_order_side_rejected(self):
        snapshot=deepcopy(self.snap);cid=self.s['rows'][0]['candidate'];o=snapshot['new_owners'][cid]
        o['entry_order']['side']='SELL' if o['entry_order']['side']=='BUY' else 'BUY'
        with self.assertRaisesRegex(ValueError,'entry_owner_side'):
            analyze(self.s,snapshot,self.r,self.policy)

    def test_rehashed_wrong_native_target_is_not_accepted(self):
        source=deepcopy(self.s);row=source['rows'][0]
        row['original_native_result']['target_price']+=.01
        row['original_pattern_event']['results'][row['cash']['side']]=deepcopy(row['original_native_result'])
        row['record_sha256']=hashlib.sha256(json.dumps(row['original_pattern_event'],sort_keys=True,
            separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
        with self.assertRaisesRegex(ValueError,'price_contract_mismatch:target_price'):
            analyze(source,self.snap,self.r,self.policy)


if __name__=='__main__':
    unittest.main()
