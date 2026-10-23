import copy
import json
import os
from pathlib import Path
from unittest import TestCase
from tools.analyze_successor_price_owned_comparison import analyze

ROOT=Path(__file__).resolve().parents[1]


class ComparisonTests(TestCase):
    def setUp(self):
        fixture=Path(os.environ.get('SUCCESSOR_PRICE_COMPARISON_FIXTURE',ROOT/'research_lab/reports'))
        self.source=json.loads((fixture/'successor_delayed_native_trace_20261013_v1.json').read_bytes())
        self.probe=json.loads((fixture/'successor_price_owned_planner_probe_20261014_local_v2.json').read_bytes())
        policy=Path(os.environ.get('SUCCESSOR_PRICE_COMPARISON_POLICY',ROOT/'research_lab/config/cpc_successor_price_owned_research_v3.json'))
        self.policy=json.loads(policy.read_bytes())

    def test_all_selected_controls_retained_with_no_hypothetical_pnl(self):
        result=analyze(self.source,self.probe,self.policy)
        self.assertEqual(result['selected_actual_sources'],5)
        self.assertEqual(result['original_trace_decisions'],34)
        self.assertFalse(result['economic_validation'])
        for row in result['rows']:
            self.assertFalse(row['original_pnl_reusable_as_new_pnl'])
            self.assertEqual(row['new_trade_outcome'],'NOT_SIMULATED')
        nil=result['rows'][0]
        self.assertEqual(nil['original_actual_outcome'],'profit_lock')
        self.assertEqual(nil['new_geometry_status'],'WAIT_KNOWN_GEOMETRY')
        self.assertEqual(nil['original_pivot_price'],nil['nearest_known_reference']['price'])
        self.assertNotEqual(nil['original_stop'],nil['proposed_stop'])

    def test_missing_or_duplicate_projection_rejected(self):
        for mode in ('missing','duplicate'):
            probe=copy.deepcopy(self.probe)
            if mode=='missing':probe['rows'].pop()
            else:probe['rows'].append(probe['rows'][0])
            with self.assertRaises(ValueError):analyze(self.source,probe,self.policy)

    def test_authority_and_price_drift_rejected(self):
        for field,value in (('eligible_for_execution',True),('entry_reference','123')):
            probe=copy.deepcopy(self.probe)
            for row in probe['rows']:
                if row['symbol']=='NILUSDT' and row['native_status']=='ENTRY_WINDOW_OBSERVED':
                    row['price_owned_proposal'][field]=value
            with self.assertRaises(ValueError):analyze(self.source,probe,self.policy)

    def test_original_hash_tamper_rejected(self):
        self.source['rows'][0]['event']['symbol']='ALTERED'
        with self.assertRaises(ValueError):analyze(self.source,self.probe,self.policy)
